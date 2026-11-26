"""Baustein Dünger: Füllstand, Verbrauch pro Tag, letzte Dosierung, Nachfüllmeldung."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import State

from .const import DUENGER_KANAELE, MAX_ZAEHLERSPRUNG_ML, conf_duenger
from .energie import Differenz
from .hilfen import als_zahl, volumen_in_ml, zahl_text
from .pflege import Tagesverlauf, reichweite_tage
from .steuerung import Baustein

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung

#: Meldung erst wieder, wenn der Füllstand so viele Prozentpunkte über der Warnschwelle lag.
WIEDER_SCHARF_AB = 5.0


@dataclass
class Kanal:
    """Ein Dünger (Kanal der Dosierpumpe)."""

    nummer: int
    name: str
    rest_eid: str | None
    menge_eid: str | None
    behaelter_ml: float
    warnung_prozent: float
    differenz: Differenz = field(default_factory=lambda: Differenz(MAX_ZAEHLERSPRUNG_ML))
    verlauf: Tagesverlauf = field(default_factory=Tagesverlauf)
    gesamt_ml: float = 0.0
    rest_berechnet_ml: float | None = None
    letzte_dosierung: dict[str, Any] | None = None
    gemeldet: str | None = None

    @property
    def berechnet(self) -> bool:
        """Füllstand wird aus Behältergröße und dosierter Menge berechnet (kein Restmengen-Sensor)."""
        return self.rest_eid is None and self.behaelter_ml > 0 and self.menge_eid is not None


class DuengerBaustein(Baustein):
    """Bis zu vier Dünger überwachen."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Kanäle aus den Optionen."""
        super().__init__(st)
        o = st.optionen
        self.kanaele: dict[int, Kanal] = {}
        for nummer in DUENGER_KANAELE:
            name = str(o.get(conf_duenger(nummer, "name")) or "").strip()
            rest = o.get(conf_duenger(nummer, "rest")) or None
            menge = o.get(conf_duenger(nummer, "menge")) or None
            if not (name or rest or menge):
                continue
            self.kanaele[nummer] = Kanal(
                nummer,
                name or f"Dünger {nummer}",
                rest,
                menge,
                float(o.get(conf_duenger(nummer, "behaelter")) or 0),
                float(o.get(conf_duenger(nummer, "warnung")) or 0),
            )

    # ------------------------------------------------------------------ Baustein

    def entitaeten(self) -> dict[str, str]:
        """Restmengen- und Mengen-Sensoren."""
        ergebnis: dict[str, str] = {}
        for k in self.kanaele.values():
            for eid in (k.rest_eid, k.menge_eid):
                if eid:
                    ergebnis[eid] = f"duenger:{k.nummer}"
        return ergebnis

    def laden(self, daten: dict[str, Any]) -> None:
        """Verlauf, Zählerstände und berechnete Restmengen."""
        for nummer_text, werte in (daten.get("kanaele") or {}).items():
            k = self.kanaele.get(int(nummer_text)) if str(nummer_text).isdigit() else None
            if k is None or not isinstance(werte, dict):
                continue
            k.verlauf = Tagesverlauf(werte.get("verlauf"))
            k.gesamt_ml = float(werte.get("gesamt_ml") or 0)
            letzter = werte.get("letzter_zaehlerstand")
            k.differenz.letzter = float(letzter) if isinstance(letzter, (int, float)) else None
            rest = werte.get("rest_berechnet_ml")
            k.rest_berechnet_ml = float(rest) if isinstance(rest, (int, float)) else None
            k.letzte_dosierung = werte.get("letzte_dosierung")
            k.gemeldet = werte.get("gemeldet")

    def speichern(self) -> dict[str, Any]:
        """Verlauf, Zählerstände und berechnete Restmengen."""
        return {
            "kanaele": {
                str(k.nummer): {
                    "verlauf": k.verlauf.tage,
                    "gesamt_ml": k.gesamt_ml,
                    "letzter_zaehlerstand": k.differenz.letzter,
                    "rest_berechnet_ml": k.rest_berechnet_ml,
                    "letzte_dosierung": k.letzte_dosierung,
                    "gemeldet": k.gemeldet,
                }
                for k in self.kanaele.values()
            }
        }

    def starten(self, jetzt: datetime) -> None:
        """Zählerstand nach dem Start übernehmen (Dosierungen während der Pause zählen mit)."""
        for k in self.kanaele.values():
            if k.berechnet and k.rest_berechnet_ml is None:
                k.rest_berechnet_ml = k.behaelter_ml
            self._menge(k, self.st.zustand(k.menge_eid), jetzt, protokollieren=False)
            self._fuellstand_pruefen(k)
        self.st.aktualisieren("duenger")

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """Dosiert oder Restmenge geändert."""
        if not self.st.bereit:
            return
        for k in self.kanaele.values():
            if entity_id == k.menge_eid:
                self._menge(k, neu, jetzt)
                self._fuellstand_pruefen(k)
                self.st.aktualisieren("duenger")
            elif entity_id == k.rest_eid:
                self._fuellstand_pruefen(k)
                self.st.aktualisieren("duenger")

    def takt(self, jetzt: datetime) -> None:
        """Tageswechsel für „heute“."""
        self.st.aktualisieren("duenger")

    # ------------------------------------------------------------------ Rechnen

    def _menge(self, k: Kanal, zustand: State | None, jetzt: datetime, protokollieren: bool = True) -> None:
        if zustand is None:
            return
        ml = volumen_in_ml(zustand.state, zustand.attributes.get("unit_of_measurement"))
        zuwachs = k.differenz.neuer_wert(ml)
        if zuwachs <= 0:
            return
        st = self.st
        k.verlauf.buchen(zuwachs, st.lokal(jetzt).date())
        k.gesamt_ml += zuwachs
        if k.berechnet:
            k.rest_berechnet_ml = max(0.0, (k.rest_berechnet_ml if k.rest_berechnet_ml is not None else k.behaelter_ml) - zuwachs)
        k.letzte_dosierung = {"zeit": jetzt.isoformat(), "menge": round(zuwachs, 2)}
        if protokollieren:
            st.ereignis(
                st.t("duenger_dosiert", name=k.name, menge=zahl_text(zuwachs, st.sprache, 1)),
                schluessel=f"duenger_{k.nummer}_gesamt",
            )
        st.speichern_spaeter()

    def rest(self, k: Kanal) -> float | None:
        """Restmenge in ml."""
        if k.rest_eid:
            zustand = self.st.zustand(k.rest_eid)
            if zustand is None:
                return None
            return volumen_in_ml(zustand.state, zustand.attributes.get("unit_of_measurement"))
        if k.berechnet:
            return k.rest_berechnet_ml
        return None

    def fuellstand(self, k: Kanal) -> float | None:
        """Füllstand in % (braucht die Behältergröße)."""
        rest = self.rest(k)
        if rest is None or k.behaelter_ml <= 0:
            return None
        return round(max(0.0, min(100.0, rest / k.behaelter_ml * 100)), 1)

    def reicht_noch(self, k: Kanal) -> float | None:
        """Reichweite in Tagen beim Verbrauch der letzten 7 Tage."""
        tage = reichweite_tage(self.rest(k), k.verlauf.mittel_pro_tag(self.st.heute()))
        return None if tage is None else round(tage, 1)

    def heute(self, k: Kanal) -> float:
        """Heute dosiert (ml)."""
        return round(k.verlauf.heute(self.st.heute()), 2)

    def _fuellstand_pruefen(self, k: Kanal) -> None:
        st = self.st
        rest = self.rest(k)
        if rest is None:
            return
        prozent = self.fuellstand(k)
        if rest <= 0.5 or (prozent is not None and prozent <= 0.5):
            if k.gemeldet != "leer":
                k.gemeldet = "leer"
                st.ereignis(
                    st.t("duenger_leer"), stufe=logging.WARNING,
                    titel=st.t("duenger_leer_titel", name=k.name), melden=True,
                    schluessel=f"duenger_{k.nummer}_gesamt",
                )
                st.speichern_spaeter()
            return
        if prozent is None:
            return
        if prozent < k.warnung_prozent and k.gemeldet is None:
            k.gemeldet = "niedrig"
            tage = self.reicht_noch(k)
            reichweite = st.t("duenger_reichweite", tage=zahl_text(tage, st.sprache, 0)) if tage is not None else ""
            st.ereignis(
                st.t(
                    "duenger_niedrig",
                    rest=zahl_text(rest, st.sprache, 0),
                    prozent=zahl_text(prozent, st.sprache, 0),
                    reichweite=reichweite,
                ),
                stufe=logging.WARNING, titel=st.t("duenger_niedrig_titel", name=k.name), melden=True,
                schluessel=f"duenger_{k.nummer}_gesamt",
            )
            st.speichern_spaeter()
        elif prozent >= k.warnung_prozent + WIEDER_SCHARF_AB and k.gemeldet is not None:
            k.gemeldet = None
            st.speichern_spaeter()

    async def async_aufgefuellt(self, nummer: int) -> None:
        """Behälter aufgefüllt (berechneter Füllstand wieder voll)."""
        st = self.st
        k = self.kanaele.get(nummer)
        if k is None or not k.berechnet:
            raise st.fehler("nicht_eingerichtet", geraet=f"Dünger {nummer}")
        k.rest_berechnet_ml = k.behaelter_ml
        k.gemeldet = None
        st.ereignis(
            st.t("duenger_aufgefuellt", name=k.name, menge=zahl_text(k.behaelter_ml, st.sprache, 0)),
            schluessel=f"duenger_{k.nummer}_gesamt",
        )
        st.speichern_spaeter()
        st.aktualisieren("duenger")

    def letzte_zeit(self, k: Kanal) -> datetime | None:
        """Zeitpunkt der letzten Dosierung."""
        if not k.letzte_dosierung or not k.letzte_dosierung.get("zeit"):
            return None
        try:
            return datetime.fromisoformat(str(k.letzte_dosierung["zeit"]))
        except ValueError:
            return None

    def letzte_menge(self, k: Kanal) -> float | None:
        """Menge der letzten Dosierung (ml)."""
        return als_zahl((k.letzte_dosierung or {}).get("menge"))
