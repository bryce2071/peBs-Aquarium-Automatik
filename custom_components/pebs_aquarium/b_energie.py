"""Baustein Energie: Verbrauch und Kosten je Gerät und gesamt."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.core import State

from .const import (
    CONF_STROMPREIS_ENTITAET,
    E_STROMPREIS,
    GERAETE,
    GESAMT,
    MAX_ZAEHLERSPRUNG_KWH,
    conf_watt,
    conf_zaehler,
)
from .energie import Differenz, Integrator, Zaehlwerk
from .hilfen import energie_in_kwh, leistung_in_w, preis_in_eur_kwh
from .steuerung import Baustein

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung

ENERGIE_EINHEITEN = ("wh", "kwh", "mwh", "gwh")
LEISTUNG_EINHEITEN = ("w", "kw", "mw")


@dataclass
class Verbraucher:
    """Ein Gerät mit Steckdose und/oder Stromzähler."""

    schluessel: str
    steckdose: str | None
    zaehler: str | None
    watt: float
    differenz: Differenz = field(default_factory=lambda: Differenz(MAX_ZAEHLERSPRUNG_KWH))
    integrator: Integrator = field(default_factory=Integrator)
    zaehlwerk: Zaehlwerk = field(default_factory=Zaehlwerk)
    an: bool = False
    laufzeit_stand: datetime | None = None

    @property
    def aktiv(self) -> bool:
        """Wird der Verbrauch erfasst (Zähler oder Steckdose mit Nennleistung)?"""
        return bool(self.zaehler) or (bool(self.steckdose) and self.watt > 0)


def zaehlerart(zustand: State | None) -> str | None:
    """„energie“ (kWh-Zähler) oder „leistung“ (W) – an Geräteklasse oder Einheit erkannt."""
    if zustand is None:
        return None
    klasse = str(zustand.attributes.get("device_class") or "")
    einheit = str(zustand.attributes.get("unit_of_measurement") or "").replace(" ", "").lower()
    if klasse == "energy" or einheit in ENERGIE_EINHEITEN:
        return "energie"
    if klasse == "power" or einheit in LEISTUNG_EINHEITEN:
        return "leistung"
    return None


class EnergieBaustein(Baustein):
    """Zählt Energie und Kosten je Stunde, Tag, Monat, Jahr."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Verbraucher aus den Optionen."""
        super().__init__(st)
        o = st.optionen
        self.preis_entitaet: str | None = o.get(CONF_STROMPREIS_ENTITAET) or None
        self.verbraucher: dict[str, Verbraucher] = {}
        for geraet in GERAETE:
            v = Verbraucher(
                geraet,
                o.get(geraet) or None,
                o.get(conf_zaehler(geraet)) or None,
                float(o.get(conf_watt(geraet)) or 0),
            )
            if v.aktiv:
                self.verbraucher[geraet] = v
        self.gesamt = Zaehlwerk()

    @property
    def vorhanden(self) -> bool:
        """Wird überhaupt etwas gezählt?"""
        return bool(self.verbraucher)

    def zaehlwerk(self, schluessel: str) -> Zaehlwerk | None:
        """Zählwerk eines Verbrauchers oder „gesamt“."""
        if schluessel == GESAMT:
            return self.gesamt if self.verbraucher else None
        v = self.verbraucher.get(schluessel)
        return v.zaehlwerk if v else None

    # ------------------------------------------------------------------ Baustein

    def entitaeten(self) -> dict[str, str]:
        """Zähler, Steckdosen und Strompreis."""
        ergebnis: dict[str, str] = {}
        for v in self.verbraucher.values():
            if v.zaehler:
                ergebnis[v.zaehler] = f"zaehler:{v.schluessel}"
            if v.steckdose:
                ergebnis[v.steckdose] = v.schluessel
        if self.preis_entitaet:
            ergebnis[self.preis_entitaet] = "strompreis"
        return ergebnis

    def laden(self, daten: dict[str, Any]) -> None:
        """Zählerstände übernehmen."""
        for schluessel, werte in (daten.get("verbraucher") or {}).items():
            v = self.verbraucher.get(schluessel)
            if v is None or not isinstance(werte, dict):
                continue
            v.zaehlwerk = Zaehlwerk.aus_dict(werte.get("zaehlwerk"))
            letzter = werte.get("letzter_zaehlerstand")
            v.differenz.letzter = float(letzter) if isinstance(letzter, (int, float)) else None
        self.gesamt = Zaehlwerk.aus_dict(daten.get("gesamt"))

    def speichern(self) -> dict[str, Any]:
        """Zählerstände."""
        return {
            "verbraucher": {
                schluessel: {
                    "zaehlwerk": v.zaehlwerk.als_dict(),
                    "letzter_zaehlerstand": v.differenz.letzter,
                }
                for schluessel, v in self.verbraucher.items()
            },
            "gesamt": self.gesamt.als_dict(),
        }

    def starten(self, jetzt: datetime) -> None:
        """Integratoren und Laufzeit ab jetzt."""
        for v in self.verbraucher.values():
            v.an = bool(self.st.ist_an(v.steckdose))
            v.laufzeit_stand = jetzt
            v.integrator.setzen(self._leistung_jetzt(v), jetzt)
            if v.zaehler and zaehlerart(self.st.zustand(v.zaehler)) == "energie":
                zustand = self.st.zustand(v.zaehler)
                assert zustand is not None
                self._buchen(v, v.differenz.neuer_wert(energie_in_kwh(zustand.state, zustand.attributes.get("unit_of_measurement"))), jetzt)
        self.st.aktualisieren("energie")

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """Zählerstand, Leistung oder Steckdose geändert."""
        if not self.st.bereit:
            return
        geaendert = False
        for v in self.verbraucher.values():
            if entity_id == v.zaehler:
                art = zaehlerart(neu)
                if art == "energie" and neu is not None:
                    kwh = v.differenz.neuer_wert(
                        energie_in_kwh(neu.state, neu.attributes.get("unit_of_measurement"))
                    )
                    self._buchen(v, kwh, jetzt)
                elif art == "leistung":
                    self._buchen(v, v.integrator.setzen(self._leistung_jetzt(v), jetzt), jetzt)
                geaendert = True
            if entity_id == v.steckdose:
                self._laufzeit(v, jetzt)
                v.an = bool(neu is not None and neu.state == "on")
                if self._art(v) == "schaetzung":
                    self._buchen(v, v.integrator.setzen(self._leistung_jetzt(v), jetzt), jetzt)
                geaendert = True
        if entity_id == self.preis_entitaet:
            geaendert = True
        if geaendert:
            self.st.aktualisieren("energie")

    def takt(self, jetzt: datetime) -> None:
        """Leistung aufintegrieren, Laufzeit zählen, Perioden weiterschalten."""
        if not self.st.bereit:
            return
        lokal = self.st.lokal(jetzt)
        for v in self.verbraucher.values():
            if self._art(v) in ("leistung", "schaetzung"):
                self._buchen(v, v.integrator.setzen(self._leistung_jetzt(v), jetzt), jetzt)
            self._laufzeit(v, jetzt)
            v.zaehlwerk.weiterschalten(lokal)
        self.gesamt.weiterschalten(lokal)
        self.st.aktualisieren("energie")

    # ------------------------------------------------------------------ Rechnen

    def _art(self, v: Verbraucher) -> str | None:
        if v.zaehler:
            art = zaehlerart(self.st.zustand(v.zaehler))
            return "zaehler" if art == "energie" else art
        if v.steckdose and v.watt > 0:
            return "schaetzung"
        return None

    def art(self, schluessel: str) -> str | None:
        """Erfassungsart eines Verbrauchers (zaehler, leistung, schaetzung)."""
        v = self.verbraucher.get(schluessel)
        return self._art(v) if v else None

    def _leistung_jetzt(self, v: Verbraucher) -> float | None:
        art = self._art(v)
        if art == "leistung":
            zustand = self.st.zustand(v.zaehler)
            if zustand is None:
                return None
            return leistung_in_w(zustand.state, zustand.attributes.get("unit_of_measurement"))
        if art == "schaetzung":
            return v.watt if self.st.ist_an(v.steckdose) else 0.0
        return None

    def leistung(self, schluessel: str) -> float | None:
        """Aktuelle Leistung in W (bei reinen kWh-Zählern unbekannt)."""
        if schluessel == GESAMT:
            werte = [self._leistung_jetzt(v) for v in self.verbraucher.values()]
            bekannte = [w for w in werte if w is not None]
            return round(sum(bekannte), 1) if bekannte else None
        v = self.verbraucher.get(schluessel)
        if v is None:
            return None
        wert = self._leistung_jetzt(v)
        return None if wert is None else round(wert, 1)

    def _laufzeit(self, v: Verbraucher, jetzt: datetime) -> None:
        if v.laufzeit_stand is not None and v.an:
            v.zaehlwerk.laufzeit_buchen((jetzt - v.laufzeit_stand).total_seconds(), self.st.lokal(jetzt))
        v.laufzeit_stand = jetzt

    def _buchen(self, v: Verbraucher, kwh: float, jetzt: datetime) -> None:
        if kwh <= 0:
            return
        lokal = self.st.lokal(jetzt)
        preis = self.preis()
        v.zaehlwerk.buchen(kwh, preis, lokal)
        self.gesamt.buchen(kwh, preis, lokal)

    def preis(self) -> float | None:
        """Strompreis in €/kWh: aus der gewählten Entität, sonst der feste Preis."""
        if self.preis_entitaet:
            zustand = self.st.zustand(self.preis_entitaet)
            if zustand is not None:
                wert = preis_in_eur_kwh(zustand.state, zustand.attributes.get("unit_of_measurement"))
                if wert is not None:
                    return wert
        return self.st.einstellungen.get(E_STROMPREIS)

    def preis_quelle(self) -> str:
        """Woher der Preis kommt."""
        if self.preis_entitaet:
            zustand = self.st.zustand(self.preis_entitaet)
            if zustand is not None and preis_in_eur_kwh(zustand.state, zustand.attributes.get("unit_of_measurement")) is not None:
                return self.preis_entitaet
            return "fest (Entität nicht verfügbar)"
        return "fest"
