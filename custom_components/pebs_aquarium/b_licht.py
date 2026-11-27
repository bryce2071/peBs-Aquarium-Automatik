"""Baustein Licht und CO2: Pläne mit beliebig vielen Zeiten, immer gedimmt, Handbetrieb, CO2 nach Licht oder eigenem Plan, pH.

Mit „Lichtplan in den Sunriser übertragen“ fährt der Sunriser die Lichtkurve selbst (Tagesplaner); die
Integration schreibt sie hinein und sendet nur noch bei Abweichungen vom Plan (von Hand, Übergang, Leck).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later

from .const import (
    CO2,
    CO2_MODUS_LICHT,
    CONF_CO2_MODUS,
    CONF_LICHT_DIMMBAR,
    CONF_LICHT_UEBERTRAGEN,
    CONF_LICHT_VERSATZ_AN,
    CONF_LICHT_VERSATZ_AUS,
    CONF_LICHT_WIEDERHOLEN,
    CONF_LICHT_ZEITQUELLE,
    CONF_PH_SENSOR,
    CONF_WERKTAG_SENSOR,
    E_CO2_FRUEHER_AUS,
    E_CO2_VORLAUF,
    E_LICHT_AUFGANG,
    E_LICHT_DIMMZEIT,
    E_LICHT_HAND_DAUER,
    E_LICHT_HAND_HELLIGKEIT,
    E_LICHT_HELLIGKEIT,
    E_LICHT_UNTERGANG,
    E_PH_ALARM,
    E_PH_HYSTERESE,
    E_PH_ZIEL,
    HALTEN_SUNRISER,
    LICHT,
    P_CO2_WERKTAG,
    P_CO2_WOCHENENDE,
    P_LICHT_WERKTAG,
    P_LICHT_WOCHENENDE,
    S_CO2_AUTOMATIK,
    S_LICHT_GLEICH,
    S_LICHTAUTOMATIK,
    SCHALT_WIEDERHOLUNG,
    SUNRISER_ABGLEICH,
    SUNRISER_NEUER_VERSUCH,
    ZEITQUELLE_SONNE,
)
from .dauer import Dauerzaehler
from .hilfen import zahl_text
from .steuerung import NICHT_DA, Baustein
from .sunriser import SUNRISER, TAGESPLANER, Kanal, kanaele, kurven_text, markierungen
from .zeitplan import (
    Tagesplan,
    braucht_sonne,
    co2_nach_ph,
    helligkeit,
    ist_werktag,
    naechste_grenze,
    plan_lesen_sicher,
    tageskurve,
    tagesplan,
    ueberblenden,
)

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung

#: Helligkeit erst nachstellen, wenn sie sich um so viele Prozentpunkte geändert hat.
HELLIGKEIT_SCHRITT = 1.0
#: Während Dimmrampen wird öfter nachgestellt als im Minutentakt (sanfter ohne Übergangsfunktion).
FEINTAKT_S = 20.0
#: Pause zwischen zwei Schreibvorgängen beim Sunriser (er bedient nur eine Verbindung gleichzeitig).
SUNRISER_PAUSE_S = 0.5


@dataclass(slots=True)
class Handbetrieb:
    """Licht von Hand an oder aus – bis zum nächsten Schaltpunkt (oder unbegrenzt ohne Automatik)."""

    an: bool
    start: datetime
    von: float
    bis: datetime | None
    ziel: float = 0.0


def _zeitpunkt(wert: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(wert)) if wert else None
    except ValueError:
        return None


class LichtBaustein(Baustein):
    """Beleuchtung (Steckdose, dimmbare Lampen, Pläne) und CO2."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Einstellungen übernehmen."""
        super().__init__(st)
        o = st.optionen
        self.steckdose: str | None = o.get(LICHT) or None
        self.dimmbar: list[str] = list(o.get(CONF_LICHT_DIMMBAR) or [])
        self.sonne = o.get(CONF_LICHT_ZEITQUELLE) == ZEITQUELLE_SONNE
        self.versatz_an = timedelta(minutes=float(o.get(CONF_LICHT_VERSATZ_AN) or 0))
        self.versatz_aus = timedelta(minutes=float(o.get(CONF_LICHT_VERSATZ_AUS) or 0))
        #: Helligkeit regelmäßig neu senden (Lampen, die einen Befehl nur kurz übernehmen, z. B. Sunriser)
        self.wiederholen = timedelta(seconds=float(o.get(CONF_LICHT_WIEDERHOLEN) or 0))
        self.werktag_sensor: str | None = o.get(CONF_WERKTAG_SENSOR) or None
        self.co2: str | None = o.get(CO2) or None
        self.co2_nach_licht = (o.get(CONF_CO2_MODUS) or CO2_MODUS_LICHT) == CO2_MODUS_LICHT
        self.ph_sensor: str | None = o.get(CONF_PH_SENSOR) or None

        self.licht_soll: float | None = None
        self._licht_befohlen: float | None = None
        #: Zuletzt gesendete Helligkeit je Lampe (mit eigener Helligkeit je Lampe verschieden)
        self._befohlen_werte: dict[str, float] = {}
        #: Wann zuletzt ein Lichtbefehl rausging (danach eine Weile kein Nachholen, bis die Lampen gemeldet haben)
        self._befohlen_um: datetime | None = None
        self.licht_vor_leck: bool | None = None
        self.co2_soll: bool | None = None
        self.ph_alarm = False
        self.hand: Handbetrieb | None = None
        #: Sanfter Übergang zum Plan (nach Handbetrieb, beim Einschalten der Automatik, nach dem Start)
        self.uebergang: tuple[datetime, float] | None = None
        self._feintakt: Callable[[], None] | None = None
        self._automatik_vorher: bool | None = None
        #: Beleuchtungsdauer: Sekunden je Tag, Woche, Monat und Jahr (mit Vorperiode)
        self.lichtzeit = Dauerzaehler()
        self._an_seit: datetime | None = None

        #: Eigene Helligkeit je Lampe (höchste Helligkeit im Plan, %) – gilt, wenn „Alle Lampen gleich hell“ aus ist
        self.lampen_helligkeit: dict[str, float] = {}

        #: Sunriser-Kanäle, in deren Tagesplaner die Lichtkurve geschrieben wird (leer = Übertragung aus)
        self.kanaele: list[Kanal] = kanaele(st.hass, self.dimmbar) if o.get(CONF_LICHT_UEBERTRAGEN) else []
        sunriser_lampen = {k.lampe for k in self.kanaele}
        #: Lampen, die weiterhin direkt gesteuert werden (keine Sunriser-Kanäle)
        self._direkt: list[str] = [eid for eid in self.dimmbar if eid not in sunriser_lampen]
        #: Betriebsart der Sunriser-Kanäle vor der Übernahme (Auswahl-Entität → Option) – zum Zurückstellen
        self.sunriser_vorher: dict[str, str] = {}
        self.sunriser_kurven: dict[str, list[tuple[int, int]]] | None = None
        self.sunriser_fehler: str | None = None
        self.sunriser_abgeglichen: datetime | None = None
        self._abgleich_laeuft = False
        self._abgleich_signatur: tuple[Any, ...] | None = None
        self._abgleich_versuch: tuple[datetime, tuple[Any, ...]] | None = None

    # ------------------------------------------------------------------ Baustein

    @property
    def licht_vorhanden(self) -> bool:
        """Steckdose oder dimmbare Lampen eingerichtet?"""
        return bool(self.steckdose or self.dimmbar)

    def entitaeten(self) -> dict[str, str]:
        """Steckdosen, Lampen, Werktag- und pH-Sensor."""
        ergebnis: dict[str, str] = {}
        if self.steckdose:
            ergebnis[self.steckdose] = LICHT
        for eid in self.dimmbar:
            ergebnis[eid] = "licht_dimmbar"
        if self.werktag_sensor:
            ergebnis[self.werktag_sensor] = "werktag"
        if self.co2:
            ergebnis[self.co2] = CO2
        if self.ph_sensor:
            ergebnis[self.ph_sensor] = "ph"
        return ergebnis

    def laden(self, daten: dict[str, Any]) -> None:
        """Lichtzustand vor einem Leckalarm, Handbetrieb, Beleuchtungsdauer."""
        wert = daten.get("licht_vor_leck")
        self.licht_vor_leck = wert if isinstance(wert, bool) else None
        hand = daten.get("hand")
        if isinstance(hand, dict) and (start := _zeitpunkt(hand.get("start"))):
            self.hand = Handbetrieb(
                bool(hand.get("an")), start, float(hand.get("von") or 0), _zeitpunkt(hand.get("bis")),
                float(hand.get("ziel") or 0),
            )
        if isinstance(daten.get("lichtzeit"), dict):
            self.lichtzeit = Dauerzaehler.aus_dict(daten["lichtzeit"])
        elif daten.get("an_heute_tag"):
            # Version 1.2 kannte nur die Licht-an-Zeit von heute – damit beginnen die Summen.
            self.lichtzeit = Dauerzaehler.aus_tageswert(daten["an_heute_tag"], float(daten.get("an_heute_s") or 0))
        vorher = daten.get("sunriser_vorher")
        if isinstance(vorher, dict):
            self.sunriser_vorher = {str(k): str(v) for k, v in vorher.items() if isinstance(v, str)}
        je_lampe = daten.get("lampen_helligkeit")
        if isinstance(je_lampe, dict):
            self.lampen_helligkeit = {
                str(k): min(100.0, max(1.0, float(v))) for k, v in je_lampe.items() if isinstance(v, (int, float))
            }

    def speichern(self) -> dict[str, Any]:
        """Lichtzustand vor einem Leckalarm, Handbetrieb, Beleuchtungsdauer."""
        hand = None
        if self.hand is not None:
            hand = {
                "an": self.hand.an,
                "start": self.hand.start.isoformat(),
                "von": self.hand.von,
                "bis": self.hand.bis.isoformat() if self.hand.bis else None,
                "ziel": self.hand.ziel,
            }
        return {
            "licht_vor_leck": self.licht_vor_leck,
            "hand": hand,
            "lichtzeit": self.lichtzeit.als_dict(),
            "sunriser_vorher": dict(self.sunriser_vorher),
            "lampen_helligkeit": dict(self.lampen_helligkeit),
        }

    def starten(self, jetzt: datetime) -> None:
        """Nach dem Start sanft auf den Plan gehen (der Sunriser fährt seine Kurve ohnehin weiter)."""
        self._licht_befohlen = None
        if self.dimmbar and self.st.schalter[S_LICHTAUTOMATIK] and self.hand is None and not self.kanaele:
            self.uebergang = (jetzt, self._ist_helligkeit())
        self._an_seit = jetzt if self.licht_an else None
        self.pruefen(jetzt)
        self._sunriser_pruefen(jetzt, sofort=True)

    def stoppen(self) -> None:
        """Feintakt beenden."""
        if self._feintakt is not None:
            self._feintakt()
            self._feintakt = None

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """pH, Werktag, Lampen oder Steckdosen geändert."""
        if entity_id in (self.steckdose, *self.dimmbar):
            self._an_zaehlen(jetzt)
            if _nicht_da(alt) and not _nicht_da(neu):
                # Lampe wieder erreichbar: Ein Befehl in der Zwischenzeit ging verloren – erneut senden.
                self._licht_befohlen = None
                self._befohlen_um = None
                if any(k.lampe == entity_id for k in self.kanaele):
                    self._sunriser_pruefen(jetzt, sofort=True)
        if entity_id in (self.ph_sensor, self.werktag_sensor, self.co2, self.steckdose) or entity_id in self.dimmbar:
            self.pruefen(jetzt)

    def takt(self, jetzt: datetime) -> None:
        """Rampen, Pläne, Licht-an-Zeit, Abgleich mit dem Sunriser."""
        self._an_zaehlen(jetzt)
        self.pruefen(jetzt)
        self._sunriser_pruefen(jetzt)

    # ------------------------------------------------------------------ Pläne

    def _werktag(self, tag: date) -> bool:
        sensor = None
        if self.werktag_sensor and tag == self.st.heute():
            sensor = self.st.ist_an(self.werktag_sensor)
        return ist_werktag(tag, sensor)

    def _tagesplan(self, schluessel_werktag: str, schluessel_wochenende: str, tag: date) -> Tagesplan:
        werktag = self._werktag(tag)
        abschnitte = plan_lesen_sicher(self.st.plaene[schluessel_werktag if werktag else schluessel_wochenende])
        sonne = self._sonnenzeiten(tag) if braucht_sonne(abschnitte) else (None, None)
        return tagesplan(
            tag, self.st.lokal().tzinfo, werktag, abschnitte, sonne, self.versatz_an, self.versatz_aus  # type: ignore[arg-type]
        )

    def licht_fenster(self, tag: date) -> Tagesplan:
        """Lichtzeiten eines Tages (beliebig viele Abschnitte)."""
        return self._tagesplan(P_LICHT_WERKTAG, P_LICHT_WOCHENENDE, tag)

    def co2_fenster(self, tag: date) -> Tagesplan:
        """CO2-Zeiten eines Tages: vor jedem Licht an / vor jedem Licht aus – oder eigener Plan."""
        st = self.st
        if self.co2_nach_licht:
            return self.licht_fenster(tag).verschoben(
                -timedelta(minutes=st.einstellungen[E_CO2_VORLAUF]),
                -timedelta(minutes=st.einstellungen[E_CO2_FRUEHER_AUS]),
            )
        return self._tagesplan(P_CO2_WERKTAG, P_CO2_WOCHENENDE, tag)

    def _sonnenzeiten(self, tag: date) -> tuple[datetime | None, datetime | None]:
        try:
            from homeassistant.helpers.sun import get_astral_event_date  # noqa: PLC0415

            aufgang = get_astral_event_date(self.st.hass, "sunrise", tag)
            untergang = get_astral_event_date(self.st.hass, "sunset", tag)
        except Exception:  # noqa: BLE001 – ohne Standort keine Sonnenzeiten
            return None, None
        return (
            self.st.lokal(aufgang) if aufgang else None,
            self.st.lokal(untergang) if untergang else None,
        )

    def _naechste_licht_grenze(self, lokal: datetime) -> datetime | None:
        heute = lokal.date()
        return naechste_grenze(lokal, [self.licht_fenster(heute), self.licht_fenster(heute + timedelta(days=1))])

    # ------------------------------------------------------------------ Steuerung

    def pruefen(self, jetzt: datetime) -> None:
        """Licht und CO2 nach Plan schalten."""
        lokal = self.st.lokal(jetzt)
        if self.licht_vorhanden:
            self._licht(lokal)
        if self.co2:
            self._co2(lokal)
        self.st.aktualisieren("licht")

    @property
    def einzeln(self) -> bool:
        """Hat jede Lampe ihre eigene Helligkeit (mehrere Lampen, „Alle Lampen gleich hell“ aus)?"""
        return len(self.dimmbar) > 1 and not self.st.schalter[S_LICHT_GLEICH]

    def lampe_helligkeit(self, entity_id: str) -> float:
        """Höchste Helligkeit einer Lampe im Plan – eigene oder die gemeinsame „Helligkeit“."""
        gemeinsam = float(self.st.einstellungen[E_LICHT_HELLIGKEIT])
        if not self.einzeln:
            return gemeinsam
        return self.lampen_helligkeit.get(entity_id, gemeinsam)

    def lampe_helligkeit_anzeige(self, entity_id: str) -> float:
        """Eigene Helligkeit einer Lampe, wie sie eingestellt ist (auch während alle gleich hell sind)."""
        return self.lampen_helligkeit.get(entity_id, float(self.st.einstellungen[E_LICHT_HELLIGKEIT]))

    async def async_lampe_helligkeit_setzen(self, entity_id: str, wert: float) -> None:
        """Eigene Helligkeit einer Lampe ändern."""
        self.lampen_helligkeit[entity_id] = min(100.0, max(1.0, float(wert)))
        self.st.speichern_spaeter()
        self.st.neu_bewerten()

    @property
    def _maximum(self) -> float:
        """Höchste Helligkeit im Plan – bei eigener Helligkeit je Lampe die der hellsten Lampe."""
        if not self.dimmbar:
            return 100.0
        if self.einzeln:
            return max(self.lampe_helligkeit(eid) for eid in self.dimmbar)
        return float(self.st.einstellungen[E_LICHT_HELLIGKEIT])

    def _lampen_wert(self, entity_id: str, soll: float) -> float:
        """Helligkeit einer Lampe zum Soll der hellsten Lampe (alle im selben Verhältnis gedimmt)."""
        if soll <= 0 or not self.einzeln:
            return soll
        bezug = self._maximum
        if bezug <= 0:
            return soll
        return max(1.0, round(soll * self.lampe_helligkeit(entity_id) / bezug, 1))

    def _hand_ziel(self) -> float:
        """Helligkeit beim Einschalten von Hand (ohne dimmbare Lampen: an = 100 %)."""
        return float(self.st.einstellungen[E_LICHT_HAND_HELLIGKEIT]) if self.dimmbar else 100.0

    @property
    def _dimmzeit(self) -> timedelta:
        return timedelta(minutes=self.st.einstellungen[E_LICHT_DIMMZEIT]) if self.dimmbar else timedelta(0)

    def _ist_helligkeit(self) -> float:
        """Aktuelle Helligkeit in % (höchste Lampe; Steckdose an = 100)."""
        werte = []
        for eid in self.dimmbar:
            zustand = self.st.zustand(eid)
            if zustand is not None and zustand.state == "on":
                werte.append(float(zustand.attributes.get("brightness") or 255) / 255 * 100)
            elif zustand is not None:
                werte.append(0.0)
        if not werte and self.steckdose:
            werte.append(100.0 if self.st.ist_an(self.steckdose) else 0.0)
        return round(max(werte), 1) if werte else 0.0

    def _licht(self, jetzt: datetime) -> None:
        st = self.st
        if st.leck_schaltet_aus(LICHT):
            if self.licht_vor_leck is None:
                self.licht_vor_leck = bool(st.ist_an(self.steckdose)) if self.steckdose else True
                st.speichern_spaeter()
            self.hand = None
            self.uebergang = None
            if self.kanaele:
                # Der Sunriser kehrt sonst nach etwa einer Minute zu seiner Kurve zurück: Aus regelmäßig halten.
                if self.steckdose:
                    st.schalten(self.steckdose, False)
                self.licht_soll = 0.0
                self._befehlen(0.0)
                self._feintakt_planen(0.0, self._maximum)
                return
            for eid in [self.steckdose, *self.dimmbar]:
                if eid:
                    st.schalten(eid, False)
            self._licht_befohlen = None
            return
        if self.licht_vor_leck is not None:
            if not st.schalter[S_LICHTAUTOMATIK] and self.steckdose and self.licht_vor_leck:
                st.schalten(self.steckdose, True)
            self.licht_vor_leck = None
            st.speichern_spaeter()

        e = st.einstellungen
        automatik = st.schalter[S_LICHTAUTOMATIK]
        dimmzeit = self._dimmzeit
        maximum = self._maximum
        if automatik and self._automatik_vorher is False and self.hand is None and self.dimmbar and not self.kanaele:
            # Automatik eben eingeschaltet: sanft vom jetzigen Licht auf den Plan
            self.uebergang = (jetzt, self._ist_helligkeit())
        self._automatik_vorher = automatik
        soll: float | None = None
        fertig_von_hand = False
        if self.hand is not None and self.hand.bis is not None and jetzt >= self.hand.bis:
            von = self.licht_soll if self.licht_soll is not None else self.hand.ziel
            self.hand = None
            self.uebergang = (jetzt, von) if automatik else None
            st.ereignis(st.t("licht_hand_ende"), logbuch=False)
            st.speichern_spaeter()
        if self.hand is not None:
            ziel = self._hand_ziel() if self.hand.an else 0.0
            if ziel != self.hand.ziel:
                # Helligkeit von Hand geändert: vom jetzigen Wert sanft zum neuen
                self.hand.von = self.licht_soll if self.licht_soll is not None else self.hand.von
                self.hand.start, self.hand.ziel = jetzt, ziel
            soll = ueberblenden(self.hand.von, ziel, self.hand.start, jetzt, dimmzeit)
            fertig_von_hand = not automatik and soll == ziel
        elif automatik:
            soll = helligkeit(
                jetzt, self.licht_fenster(jetzt.date()), maximum,
                timedelta(minutes=e[E_LICHT_AUFGANG]), timedelta(minutes=e[E_LICHT_UNTERGANG]), dimmzeit,
            )
            if self.uebergang is not None:
                start, von = self.uebergang
                if jetzt >= start + dimmzeit:
                    self.uebergang = None
                else:
                    soll = ueberblenden(von, soll, start, jetzt, dimmzeit)
        else:
            self.licht_soll = None
            self._licht_befohlen = None
            self.uebergang = None
            return

        if 0 < soll < 1:
            soll = 1.0
        self.licht_soll = soll
        self._befehlen(soll)
        if fertig_von_hand:
            # Ohne Automatik bleibt das Licht danach einfach so, bis du es wieder schaltest.
            self.hand = None
            self.licht_soll = None
            self._licht_befohlen = None
            st.speichern_spaeter()
        self._feintakt_planen(soll, maximum)

    @property
    def sunriser_aktiv(self) -> bool:
        """Fährt der Sunriser die Lichtkurve gerade selbst (Übertragung eingerichtet und Lichtautomatik an)?"""
        return bool(self.kanaele) and self.st.schalter[S_LICHTAUTOMATIK]

    @property
    def _abweichung(self) -> bool:
        """Weicht das Licht gerade vom Plan ab (von Hand, sanfter Übergang, Leckalarm)?"""
        return self.hand is not None or self.uebergang is not None or self.st.leck_schaltet_aus(LICHT)

    def _befehl_lampen(self) -> list[str]:
        """Lampen, die jetzt Befehle bekommen – Sunriser-Kanäle mit Übertragung nur bei Abweichungen vom Plan."""
        if self.sunriser_aktiv and not self._abweichung:
            return self._direkt
        return self.dimmbar

    def _halten_alle(self) -> timedelta:
        """Wie oft die Helligkeit neu gesendet wird – Sunriser-Kanäle bei Abweichungen vom Plan spätestens alle 30 s."""
        if self.kanaele and self._abweichung:
            return min(self.wiederholen, HALTEN_SUNRISER) if self.wiederholen > timedelta(0) else HALTEN_SUNRISER
        return self.wiederholen

    def _wiederholen_faellig(self, soll: float) -> bool:
        """Soll die Helligkeit jetzt erneut gesendet werden (Einstellung „Befehl wiederholen“, Sunriser-Übertragung)?"""
        halten = self._halten_alle()
        if halten <= timedelta(0) or not self.dimmbar or self._befohlen_um is None:
            return False
        if soll <= 0 and not (self.kanaele and self._abweichung):
            return False
        return self.st.utc() - self._befohlen_um >= halten - timedelta(seconds=1)

    def _weicht_ab(self, soll: float, lampen: list[str]) -> bool:
        """Passt An/Aus der Lampen nicht zum letzten Befehl (verloren gegangen, Programm der Lampe)?"""
        jetzt = self.st.utc()
        if self._befohlen_um is not None and jetzt - self._befohlen_um < SCHALT_WIEDERHOLUNG:
            return False
        an = soll > 0
        geprueft = lampen or ([self.steckdose] if self.steckdose else [])
        return any((ist := self.st.ist_an(eid)) is not None and ist != an for eid in geprueft)

    def _befehlen(self, soll: float) -> None:
        st = self.st
        lampen = self._befehl_lampen()
        if self.dimmbar and not lampen:
            # Nur Sunriser-Kanäle, die dem Plan folgen: Der Sunriser fährt die Kurve selbst.
            self._licht_befohlen = None
            self._befohlen_um = None
            return
        befohlen = self._licht_befohlen
        werte = [(eid, self._lampen_wert(eid, soll)) for eid in lampen]
        gleich = befohlen is not None and (soll > 0) == (befohlen > 0) and (
            all(abs(wert - self._befohlen_werte.get(eid, -100.0)) < HELLIGKEIT_SCHRITT for eid, wert in werte)
            if self.dimmbar
            else abs(soll - befohlen) < HELLIGKEIT_SCHRITT
        )
        if gleich:
            if self._wiederholen_faellig(soll):
                pass  # regelmäßig neu senden, damit die Lampe nicht zu ihrem eigenen Programm zurückkehrt
            elif self._weicht_ab(soll, lampen):
                st.ereignis(st.t("licht_nachgeholt"), logbuch=False)
            else:
                return
        if self.dimmbar:
            st.licht_setzen_gruppe(werte, uebergang=FEINTAKT_S - 1)
            self._befohlen_werte = dict(werte)
        elif self.steckdose:
            st.schalten(self.steckdose, soll > 0, erzwingen=befohlen is None or gleich or (soll > 0) != (befohlen > 0))
        if befohlen is None or (soll > 0) != (befohlen > 0):
            st.ereignis(
                st.t("licht_an", helligkeit=round(soll)) if soll > 0 else st.t("licht_aus"),
                logbuch=False,
            )
        self._licht_befohlen = soll
        self._befohlen_um = st.utc()

    def _feintakt_planen(self, soll: float, maximum: float) -> None:
        """Während einer Rampe alle 20 s nachstellen – Helligkeit halten, wo die Lampe sonst ihr Programm fährt."""
        if not self.dimmbar or self._feintakt is not None:
            return
        if not self._befehl_lampen():
            return  # der Sunriser fährt die Kurve selbst
        in_rampe = (
            (self.hand is None and 0 < soll < maximum)
            or self.uebergang is not None
            or (self.hand is not None and soll != self.hand.ziel)
        )
        halten = self._halten_alle()
        dauerhaft = halten > timedelta(0) and (soll > 0 or (bool(self.kanaele) and self._abweichung))
        if not in_rampe and not dauerhaft:
            return
        verzoegerung = FEINTAKT_S if in_rampe else halten.total_seconds()

        @callback
        def weiter(_jetzt: datetime) -> None:
            # Als Callback in der Ereignisschleife – ohne @callback liefe das in einem Hilfsthread.
            self._feintakt = None
            if self.st.bereit:
                self.pruefen(self.st.utc())

        self._feintakt = async_call_later(self.st.hass, verzoegerung, weiter)

    # ------------------------------------------------------------------ Sunriser

    def _tageskurven(self, tag: date) -> dict[str, list[tuple[int, int]]]:
        """Lichtkurve eines Tages je Sunriser-Kanal (Lampe → Stützpunkte) – mit der Helligkeit der Lampe."""
        e = self.st.einstellungen
        plan = self.licht_fenster(tag)
        auf, ab = timedelta(minutes=e[E_LICHT_AUFGANG]), timedelta(minutes=e[E_LICHT_UNTERGANG])
        return {
            k.lampe: tageskurve(plan, tag, self.lampe_helligkeit(k.lampe), auf, ab, self._dimmzeit)
            for k in self.kanaele
        }

    def _kurven_text(self, kurven: dict[str, list[tuple[int, int]]]) -> str:
        return kurven_text({k.pwm: kurven[k.lampe] for k in self.kanaele if k.lampe in kurven})

    def _signatur(self, aktiv: bool, kurven: dict[str, list[tuple[int, int]]] | None) -> tuple[Any, ...]:
        """Alles, wovon der Abgleich abhängt – ändert sich etwas davon, wird sofort abgeglichen."""
        st = self.st
        return (
            aktiv,
            tuple(sorted((lampe, tuple(kurve)) for lampe, kurve in (kurven or {}).items())),
            tuple(
                (k.lampe, st.verfuegbar(k.lampe), getattr(st.zustand(k.manager), "state", None))
                for k in self.kanaele
            ),
            tuple(sorted(self.sunriser_vorher.items())),
        )

    def _sunriser_pruefen(self, jetzt: datetime, *, sofort: bool = False) -> None:
        """Lichtkurve und Betriebsart der Sunriser-Kanäle im Hintergrund abgleichen, wenn nötig."""
        st = self.st
        if (not self.kanaele and not self.sunriser_vorher) or self._abgleich_laeuft or not st.bereit:
            return
        aktiv = self.sunriser_aktiv
        kurven = self._tageskurven(st.lokal(jetzt).date()) if aktiv else None
        signatur = self._signatur(aktiv, kurven)
        if not sofort:
            if (
                signatur == self._abgleich_signatur
                and self.sunriser_abgeglichen is not None
                and jetzt - self.sunriser_abgeglichen < SUNRISER_ABGLEICH
            ):
                return
            if self._abgleich_versuch is not None:
                zuletzt, alte = self._abgleich_versuch
                if alte == signatur and jetzt - zuletzt < SUNRISER_NEUER_VERSUCH:
                    return
        self._abgleich_laeuft = True
        st.hintergrund(self._async_abgleichen(aktiv, kurven, signatur), "sunriser")

    def _sunriser_geladen(self) -> bool:
        """Ist die Sunriser-Integration fertig geladen? Beim Start von Home Assistant kommt sie manchmal später."""
        return any(
            eintrag.domain == SUNRISER and eintrag.state is ConfigEntryState.LOADED
            for eintrag in self.st.hass.config_entries.async_entries(SUNRISER)
        )

    async def _async_dienst(self, domain: str, dienst: str, daten: dict[str, Any], *, antwort: bool = False) -> Any:
        async with asyncio.timeout(30):
            return await self.st.hass.services.async_call(domain, dienst, daten, blocking=True, return_response=antwort)

    async def _async_abgleichen(
        self, aktiv: bool, kurven: dict[str, list[tuple[int, int]]] | None, signatur: tuple[Any, ...]
    ) -> None:
        """Kurve schreiben und Kanäle auf „Tagesplaner“ stellen – oder die frühere Betriebsart zurückstellen."""
        st = self.st
        geschrieben = 0
        umgestellt = 0
        offen = False
        try:
            if not self._sunriser_geladen():
                offen = True  # beim nächsten Takt erneut
            elif aktiv and kurven is not None:
                for kanal in self.kanaele:
                    if not st.verfuegbar(kanal.lampe):
                        offen = True
                        continue
                    geschrieben += await self._async_kurve_schreiben(kanal, markierungen(kurven[kanal.lampe]))
                    umgestellt += await self._async_tagesplaner(kanal)
            else:
                umgestellt, offen = await self._async_zurueckstellen()
        except Exception as err:  # noqa: BLE001 – der Sunriser darf die Integration nicht anhalten
            meldung = str(err) or type(err).__name__
            if meldung != self.sunriser_fehler:
                st.ereignis(st.t("sunriser_fehler", fehler=meldung), stufe=logging.WARNING)
            self.sunriser_fehler = meldung
            self._abgleich_versuch = (st.utc(), signatur)  # nicht im Minutentakt wiederholen
        else:
            self._abgleich_versuch = None
            if not offen:
                self.sunriser_abgeglichen = st.utc()
                self._abgleich_signatur = self._signatur(aktiv, kurven)
            self.sunriser_fehler = None
            self.sunriser_kurven = kurven if aktiv else None
            if geschrieben and kurven is not None:
                st.ereignis(st.t("sunriser_uebertragen", anzahl=geschrieben, kurve=self._kurven_text(kurven)))
            if umgestellt:
                st.ereignis(st.t("sunriser_uebernommen" if aktiv else "sunriser_zurueck", anzahl=umgestellt))
        finally:
            self._abgleich_laeuft = False
            st.speichern_spaeter()
            st.aktualisieren("licht")

    async def _async_kurve_schreiben(self, kanal: Kanal, soll: list[dict[str, Any]]) -> int:
        """Tagesplaner eines Kanals schreiben, wenn er nicht schon so ist (1 = geschrieben)."""
        antwort = await self._async_dienst(SUNRISER, "get_dayplanner_schedule", kanal.dienstdaten(), antwort=True)
        if isinstance(antwort, dict) and antwort.get("markers") == soll:
            return 0
        await self._async_dienst(SUNRISER, "set_dayplanner_schedule", {**kanal.dienstdaten(), "markers": soll})
        await asyncio.sleep(SUNRISER_PAUSE_S)
        return 1

    async def _async_tagesplaner(self, kanal: Kanal) -> int:
        """Kanal auf „Tagesplaner“ stellen und seine bisherige Betriebsart merken (1 = umgestellt)."""
        if kanal.manager is None:
            raise HomeAssistantError(self.st.t("sunriser_ohne_betriebsart", kanal=kanal.pwm))
        zustand = self.st.zustand(kanal.manager)
        if zustand is None or zustand.state in NICHT_DA:
            raise HomeAssistantError(self.st.t("sunriser_ohne_betriebsart", kanal=kanal.pwm))
        if zustand.state == TAGESPLANER:
            return 0
        self.sunriser_vorher.setdefault(kanal.manager, zustand.state)
        await self._async_dienst("select", "select_option", {"entity_id": kanal.manager, "option": TAGESPLANER})
        await asyncio.sleep(SUNRISER_PAUSE_S)
        return 1

    async def _async_zurueckstellen(self) -> tuple[int, bool]:
        """Kanäle wieder auf ihre frühere Betriebsart stellen (z. B. Wochenplaner) – ``(umgestellt, offen)``."""
        umgestellt = 0
        offen = False
        for manager, vorher in list(self.sunriser_vorher.items()):
            zustand = self.st.zustand(manager)
            if zustand is not None and zustand.state in NICHT_DA:
                offen = True
                continue
            if zustand is not None and zustand.state == TAGESPLANER and vorher != TAGESPLANER:
                await self._async_dienst("select", "select_option", {"entity_id": manager, "option": vorher})
                umgestellt += 1
                await asyncio.sleep(SUNRISER_PAUSE_S)
            self.sunriser_vorher.pop(manager, None)
        return umgestellt, offen

    def helligkeit_attribute(self) -> dict[str, Any]:
        """Eigene Helligkeit je Lampe (nur mit mehreren dimmbaren Lampen)."""
        if len(self.dimmbar) < 2:
            return {}
        soll = self.licht_soll
        return {
            "alle_gleich": not self.einzeln,
            "helligkeit_je_lampe": {
                eid: (self._lampen_wert(eid, soll) if soll is not None else None) for eid in self.dimmbar
            },
        }

    def sunriser_attribute(self) -> dict[str, Any]:
        """Stand der Übertragung in den Sunriser (nur wenn eingerichtet)."""
        if not self.kanaele and not self.sunriser_vorher:
            return {}
        return {
            "sunriser_uebertragung": self.sunriser_aktiv,
            "sunriser_kanaele": [k.pwm for k in self.kanaele],
            "sunriser_kurve": self._kurven_text(self._tageskurven(self.st.heute())) if self.sunriser_aktiv else None,
            "sunriser_abgeglichen": self.sunriser_abgeglichen.isoformat() if self.sunriser_abgeglichen else None,
            "sunriser_fehler": self.sunriser_fehler,
        }

    def _an_zaehlen(self, jetzt: datetime) -> None:
        """Licht-an-Zeit in Tag, Woche, Monat und Jahr buchen – eine Spanne über Mitternacht wird geteilt."""
        st = self.st
        lokal = st.lokal(jetzt)
        if self._an_seit is not None and jetzt > self._an_seit:
            beginn = self._an_seit
            mitternacht = lokal.replace(hour=0, minute=0, second=0, microsecond=0)
            if beginn < mitternacht:
                self.lichtzeit.buchen((mitternacht - beginn).total_seconds(), st.lokal(beginn))
                beginn = mitternacht
            self.lichtzeit.buchen((jetzt - beginn).total_seconds(), lokal)
        else:
            self.lichtzeit.weiterschalten(lokal)
        self._an_seit = jetzt if self.licht_an else None

    def _co2(self, jetzt: datetime) -> None:
        st = self.st
        e = st.einstellungen
        ph = st.zahl(self.ph_sensor)
        if ph is not None and not 3.0 <= ph <= 11.0:
            ph = None
        if ph is not None and ph < e[E_PH_ALARM]:
            if not self.ph_alarm:
                self.ph_alarm = True
                st.ereignis(
                    st.t("ph_alarm", ph=zahl_text(ph, st.sprache, 2), grenze=zahl_text(e[E_PH_ALARM], st.sprache, 2)),
                    stufe=logging.WARNING, titel=st.t("ph_alarm_titel"), melden=True,
                )
        elif self.ph_alarm and ph is not None and ph >= e[E_PH_ALARM] + 0.1:
            self.ph_alarm = False
            st.ereignis(st.t("ph_alarm_ende", ph=zahl_text(ph, st.sprache, 2)), titel=st.t("ph_alarm_ende", ph=zahl_text(ph, st.sprache, 2)), melden=True)
        if not st.schalter[S_CO2_AUTOMATIK]:
            self.co2_soll = None
            if self.ph_alarm or st.leck_schaltet_aus(CO2):
                st.schalten(self.co2, False)
            return
        soll = self.co2_fenster(jetzt.date()).enthaelt(jetzt)
        if soll and ph is not None:
            nach_ph = co2_nach_ph(ph, e[E_PH_ZIEL], e[E_PH_HYSTERESE], st.ist_an(self.co2))
            soll = bool(nach_ph)
        if self.ph_alarm or st.leck_schaltet_aus(CO2):
            soll = False
        if soll != self.co2_soll and self.co2_soll is not None:
            st.ereignis(st.t("co2_an") if soll else st.t("co2_aus"), logbuch=False)
        self.co2_soll = soll
        st.schalten(self.co2, soll)

    # ------------------------------------------------------------------ Werte für Entitäten

    def plan_text(self, fenster: Tagesplan) -> str | None:
        """„06:00–13:00, 15:00–23:30“ – so viele Abschnitte wie geplant."""
        abschnitte = fenster.abschnitte()
        if not abschnitte:
            return None
        return ", ".join(f"{self.st.lokal(von):%H:%M}–{self.st.lokal(bis):%H:%M}" for von, bis in abschnitte)

    def _stunden(self, plan: Tagesplan) -> float:
        return round(plan.dauer.total_seconds() / 3600, 2)

    def lichtdauer_heute(self) -> float:
        """Geplante Beleuchtungsdauer heute in Stunden."""
        return self._stunden(self.licht_fenster(self.st.heute()))

    def lichtdauer_attribute(self) -> dict[str, Any]:
        """Geplante Dauer für Werktag, Wochenende und morgen."""
        heute = self.st.heute()
        zone = self.st.lokal().tzinfo

        def dauer(schluessel: str) -> float:
            abschnitte = plan_lesen_sicher(self.st.plaene[schluessel])
            sonne = self._sonnenzeiten(heute) if braucht_sonne(abschnitte) else (None, None)
            plan = tagesplan(heute, zone, True, abschnitte, sonne, self.versatz_an, self.versatz_aus)  # type: ignore[arg-type]
            return self._stunden(plan)

        return {
            "werktag": dauer(P_LICHT_WERKTAG),
            "wochenende": dauer(P_LICHT_WOCHENENDE),
            "morgen": self._stunden(self.licht_fenster(heute + timedelta(days=1))),
        }

    def lichtstunden(self, art: str) -> float:
        """Beleuchtungsdauer der laufenden Periode (tag, woche, monat, jahr) in Stunden – gemessen."""
        lokal = self.st.lokal()
        self.lichtzeit.weiterschalten(lokal)
        sekunden = self.lichtzeit.periode(art).sekunden
        if self._an_seit is not None:
            beginn = max(self._an_seit, lokal.replace(hour=0, minute=0, second=0, microsecond=0))
            sekunden += max(0.0, (self.st.utc() - beginn).total_seconds())
        return round(sekunden / 3600, 2)

    def lichtstunden_attribute(self, art: str) -> dict[str, Any]:
        """Vorperiode (gestern, letzte Woche …), Durchschnitt je Tag, beim Tag auch die Dauer laut Plan."""
        periode = self.lichtzeit.periode(art)
        attribute: dict[str, Any] = {
            "vorperiode": None if periode.vor_sekunden is None else round(periode.vor_sekunden / 3600, 2),
            "vorperiode_schluessel": periode.vor_schluessel,
            "gezaehlt_seit": self.lichtzeit.seit,
        }
        if art == "tag":
            attribute["laut_plan"] = self.lichtdauer_heute()
        else:
            schnitt = self.lichtzeit.schnitt_pro_tag(art, self.st.lokal())
            attribute["schnitt_pro_tag"] = None if schnitt is None else round(schnitt / 3600, 2)
        return attribute

    def licht_attribute(self) -> dict[str, Any]:
        """Plan von heute und morgen, nächste Schaltung, Soll-Helligkeit, Handbetrieb, Sunriser-Übertragung."""
        heute = self.st.heute()
        f_heute = self.licht_fenster(heute)
        f_morgen = self.licht_fenster(heute + timedelta(days=1))
        naechste = naechste_grenze(self.st.lokal(), [f_heute, f_morgen])
        return {
            "werktag": f_heute.werktag,
            "heute": self.plan_text(f_heute),
            "morgen": self.plan_text(f_morgen),
            "naechste_schaltung": naechste.isoformat() if naechste else None,
            "helligkeit_soll": self.licht_soll,
            "automatik": self.st.schalter[S_LICHTAUTOMATIK],
            "handbetrieb": None if self.hand is None else ("an" if self.hand.an else "aus"),
            "handbetrieb_bis": self.hand.bis.isoformat() if self.hand and self.hand.bis else None,
            **self.helligkeit_attribute(),
            **self.sunriser_attribute(),
        }

    def co2_attribute(self) -> dict[str, Any]:
        """CO2-Plan und pH."""
        heute = self.st.heute()
        f_heute = self.co2_fenster(heute)
        f_morgen = self.co2_fenster(heute + timedelta(days=1))
        naechste = naechste_grenze(self.st.lokal(), [f_heute, f_morgen])
        return {
            "heute": self.plan_text(f_heute),
            "morgen": self.plan_text(f_morgen),
            "dauer_heute": self._stunden(f_heute),
            "naechste_schaltung": naechste.isoformat() if naechste else None,
            "nach_licht": self.co2_nach_licht,
            "ph": self.st.zahl(self.ph_sensor),
            "automatik": self.st.schalter[S_CO2_AUTOMATIK],
        }

    async def async_licht_schalten(self, an: bool) -> None:
        """Licht von Hand an oder aus – gedimmt; mit Automatik bis zum nächsten Schaltpunkt."""
        st = self.st
        if not self.licht_vorhanden:
            raise st.fehler("nicht_eingerichtet", geraet=st.t("rolle_beleuchtung"))
        jetzt = st.utc()
        lokal = st.lokal(jetzt)
        von = self.licht_soll if self.licht_soll is not None else self._ist_helligkeit()
        bis: datetime | None = None
        if st.schalter[S_LICHTAUTOMATIK]:
            bis = self._naechste_licht_grenze(lokal)
            dauer = float(st.einstellungen[E_LICHT_HAND_DAUER])
            if an and dauer > 0 and not self.licht_fenster(lokal.date()).enthaelt(lokal):
                ende = lokal + timedelta(minutes=dauer)
                bis = min(bis, ende) if bis else ende
        self.hand = Handbetrieb(an, lokal, von, bis, self._hand_ziel() if an else 0.0)
        self.uebergang = None
        if bis is not None:
            st.ereignis(st.t("licht_hand_an_bis" if an else "licht_hand_aus_bis", uhrzeit=f"{st.lokal(bis):%H:%M}"))
        else:
            st.ereignis(st.t("licht_hand_an" if an else "licht_hand_aus"))
        st.speichern_spaeter()
        self.pruefen(jetzt)

    async def async_co2_schalten(self, an: bool) -> None:
        """CO2 von Hand."""
        st = self.st
        if not self.co2:
            raise st.fehler("nicht_eingerichtet", geraet=st.t("rolle_co2"))
        st.schalten(self.co2, an, erzwingen=True)

    @property
    def licht_an(self) -> bool | None:
        """Ist das Licht an (Steckdose oder irgendeine Lampe)?"""
        werte = [self.st.ist_an(eid) for eid in [self.steckdose, *self.dimmbar] if eid]
        if any(wert is True for wert in werte):
            return True
        if werte and all(wert is False for wert in werte):
            return False
        return None


def _nicht_da(zustand: State | None) -> bool:
    """Kein Zustand oder nicht erreichbar."""
    return zustand is None or zustand.state in NICHT_DA
