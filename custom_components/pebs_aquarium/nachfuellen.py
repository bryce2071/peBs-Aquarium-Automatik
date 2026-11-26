"""Nachfüllautomatik ohne Home Assistant.

Ablauf: Meldet der Wasserstandssensor „zu wenig“ lang genug, läuft die Pumpe –
höchstens bis zur maximalen Laufzeit. Sicherungen: zweiter Sensor (Überlauf-
schutz), Höchstlaufzeit, Pause zwischen zwei Läufen, Tageshöchstmenge, Leckage.
Wird eine Sicherung ausgelöst, sperrt die Automatik, bis jemand entsperrt.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any


class NfZustand(StrEnum):
    """Zustand der Nachfüllautomatik."""

    AUS = "aus"
    BEREIT = "bereit"
    WARTET = "wartet"
    PAUSE = "pause"
    LAEUFT = "laeuft"
    NACHLAUF = "nachlauf"
    GESPERRT = "gesperrt"


class NfSperre(StrEnum):
    """Warum die Nachfüllautomatik gesperrt ist."""

    LAUFZEIT = "laufzeit"
    TAGESMENGE = "tagesmenge"
    WIDERSPRUCH = "widerspruch"
    LECKAGE = "leckage"
    PUMPE = "pumpe"


class NfEnde(StrEnum):
    """Wie ein Lauf endete."""

    VOLL = "voll"
    UEBERLAUFSCHUTZ = "ueberlaufschutz"
    LAUFZEIT = "laufzeit"
    UNTERBROCHEN = "unterbrochen"
    SENSOR = "sensor"
    LECKAGE = "leckage"
    PUMPE = "pumpe"


@dataclass(slots=True)
class NfEinstellungen:
    """Grenzen der Nachfüllautomatik."""

    max_laufzeit: timedelta = timedelta(seconds=60)
    verzoegerung: timedelta = timedelta(seconds=30)
    nachlauf: timedelta = timedelta(0)
    pause: timedelta = timedelta(minutes=60)
    max_laeufe_tag: int = 6
    max_liter_tag: float = 0.0
    foerdermenge_l_h: float = 0.0


@dataclass(slots=True)
class NfEingaenge:
    """Aktuelle Lage für eine Prüfung."""

    freigabe: bool
    """Automatik eingeschaltet."""
    niedrig: bool | None
    """Wasser fehlt (``None``: Sensor nicht verfügbar)."""
    hoch: bool | None = None
    """Überlaufschutz meldet „zu hoch“ (``None``: kein Sensor oder nicht verfügbar)."""
    unterbrechen: bool = False
    """Z. B. Wartung/Wasserwechsel: nicht nachfüllen, aber nicht sperren."""
    leckage: bool = False
    pumpe_verfuegbar: bool = True
    hand: bool = False
    """„Jetzt nachfüllen“ gedrückt: Verzögerung und Pause überspringen."""


@dataclass(slots=True)
class NfAktion:
    """Ergebnis einer Prüfung."""

    pumpe: bool | None
    """Soll der Pumpe (``None``: nichts tun)."""
    gestartet: bool = False
    beendet: NfEnde | None = None
    gesperrt: NfSperre | None = None
    liter: float | None = None
    """Bei beendetem Lauf: gepumpte Menge (bei bekannter Fördermenge)."""
    dauer_s: float | None = None
    naechste_pruefung: datetime | None = None


@dataclass
class Nachfuellautomatik:
    """Zustandsautomat der Nachfüllung."""

    einstellungen: NfEinstellungen = field(default_factory=NfEinstellungen)
    zustand: NfZustand = NfZustand.AUS
    sperre: NfSperre | None = None
    niedrig_seit: datetime | None = None
    lauf_start: datetime | None = None
    nachlauf_bis: datetime | None = None
    letztes_ende: datetime | None = None
    tag: str | None = None
    laeufe_heute: int = 0
    liter_heute: float = 0.0
    liter_gesamt: float = 0.0
    letzter_lauf: dict[str, Any] | None = None
    hand_angefordert: bool = False
    hand_lauf: bool = False

    # ------------------------------------------------------------------ Speicher

    def als_dict(self) -> dict[str, Any]:
        """Dauerhafte Werte (ohne laufenden Lauf – nach Neustart ist die Pumpe aus)."""
        return {
            "sperre": self.sperre.value if self.sperre else None,
            "letztes_ende": self.letztes_ende.isoformat() if self.letztes_ende else None,
            "tag": self.tag,
            "laeufe_heute": self.laeufe_heute,
            "liter_heute": self.liter_heute,
            "liter_gesamt": self.liter_gesamt,
            "letzter_lauf": self.letzter_lauf,
        }

    def laden(self, daten: dict[str, Any] | None) -> None:
        """Gespeicherte Werte übernehmen."""
        if not isinstance(daten, dict):
            return
        try:
            self.sperre = NfSperre(daten["sperre"]) if daten.get("sperre") else None
        except ValueError:
            self.sperre = None
        if daten.get("letztes_ende"):
            try:
                self.letztes_ende = datetime.fromisoformat(daten["letztes_ende"])
            except (TypeError, ValueError):
                self.letztes_ende = None
        self.tag = daten.get("tag")
        self.laeufe_heute = int(daten.get("laeufe_heute") or 0)
        self.liter_heute = float(daten.get("liter_heute") or 0.0)
        self.liter_gesamt = float(daten.get("liter_gesamt") or 0.0)
        self.letzter_lauf = daten.get("letzter_lauf")
        if self.sperre is not None:
            self.zustand = NfZustand.GESPERRT

    # ------------------------------------------------------------------ Bedienung

    @property
    def laeuft(self) -> bool:
        """Pumpt gerade?"""
        return self.zustand in (NfZustand.LAEUFT, NfZustand.NACHLAUF)

    def entsperren(self) -> None:
        """Sperre aufheben (Taste im Dashboard)."""
        self.sperre = None
        self.zustand = NfZustand.BEREIT
        self.niedrig_seit = None

    def sperren(self, grund: NfSperre) -> None:
        """Von außen sperren (z. B. Leckage)."""
        self.sperre = grund
        self.zustand = NfZustand.GESPERRT

    def hand_starten(self) -> None:
        """Beim nächsten Prüfen sofort nachfüllen, falls Wasser fehlt."""
        self.hand_angefordert = True

    # ------------------------------------------------------------------ Prüfung

    def _tageswechsel(self, heute: date) -> None:
        schluessel = heute.isoformat()
        if self.tag != schluessel:
            self.tag = schluessel
            self.laeufe_heute = 0
            self.liter_heute = 0.0

    def _beenden(self, jetzt: datetime, ende: NfEnde, sperre: NfSperre | None = None) -> NfAktion:
        dauer = (jetzt - self.lauf_start).total_seconds() if self.lauf_start else 0.0
        liter: float | None = None
        if self.einstellungen.foerdermenge_l_h > 0:
            liter = self.einstellungen.foerdermenge_l_h * dauer / 3600.0
            self.liter_heute += liter
            self.liter_gesamt += liter
        self.letzter_lauf = {
            "beginn": self.lauf_start.isoformat() if self.lauf_start else None,
            "ende": jetzt.isoformat(),
            "dauer_s": round(dauer, 1),
            "liter": None if liter is None else round(liter, 3),
            "ergebnis": ende.value,
        }
        self.lauf_start = None
        self.nachlauf_bis = None
        self.niedrig_seit = None
        self.letztes_ende = jetzt
        self.hand_angefordert = False
        self.hand_lauf = False
        if sperre is not None:
            self.sperre = sperre
            self.zustand = NfZustand.GESPERRT
        else:
            self.zustand = NfZustand.BEREIT
        return NfAktion(False, beendet=ende, gesperrt=sperre, liter=liter, dauer_s=dauer)

    def pruefen(self, jetzt: datetime, heute: date, e: NfEingaenge) -> NfAktion:
        """Lage bewerten und sagen, was mit der Pumpe geschehen soll."""
        self._tageswechsel(heute)
        einst = self.einstellungen
        if e.hand:
            self.hand_angefordert = True

        if self.laeuft:
            return self._pruefen_laufend(jetzt, e)

        if self.sperre is not None:
            self.zustand = NfZustand.GESPERRT
            self.hand_angefordert = False
            return NfAktion(False)
        if e.leckage:
            self.sperren(NfSperre.LECKAGE)
            return NfAktion(False, gesperrt=NfSperre.LECKAGE)
        if not e.freigabe and not self.hand_angefordert:
            self.zustand = NfZustand.AUS
            self.niedrig_seit = None
            return NfAktion(False)
        if e.unterbrechen:
            self.zustand = NfZustand.PAUSE
            self.niedrig_seit = None
            self.hand_angefordert = False
            return NfAktion(False)
        if e.hoch is True and e.niedrig is True:
            self.sperren(NfSperre.WIDERSPRUCH)
            return NfAktion(False, gesperrt=NfSperre.WIDERSPRUCH)
        if e.niedrig is not True or e.hoch is True:
            self.zustand = NfZustand.BEREIT
            self.niedrig_seit = None
            self.hand_angefordert = False
            return NfAktion(False)

        if self.niedrig_seit is None:
            self.niedrig_seit = jetzt
        if not self.hand_angefordert:
            frei_ab = self.niedrig_seit + einst.verzoegerung
            if self.letztes_ende is not None:
                frei_ab = max(frei_ab, self.letztes_ende + einst.pause)
            if jetzt < frei_ab:
                self.zustand = NfZustand.WARTET
                return NfAktion(None, naechste_pruefung=frei_ab)
        if self.laeufe_heute >= einst.max_laeufe_tag > 0 or (
            einst.max_liter_tag > 0 and self.liter_heute >= einst.max_liter_tag
        ):
            self.sperren(NfSperre.TAGESMENGE)
            self.hand_angefordert = False
            return NfAktion(False, gesperrt=NfSperre.TAGESMENGE)
        if not e.pumpe_verfuegbar:
            self.zustand = NfZustand.WARTET
            return NfAktion(None)

        self.zustand = NfZustand.LAEUFT
        self.lauf_start = jetzt
        self.laeufe_heute += 1
        self.hand_lauf = self.hand_angefordert
        self.hand_angefordert = False
        return NfAktion(True, gestartet=True, naechste_pruefung=jetzt + einst.max_laufzeit)

    def _pruefen_laufend(self, jetzt: datetime, e: NfEingaenge) -> NfAktion:
        einst = self.einstellungen
        assert self.lauf_start is not None
        if e.leckage:
            return self._beenden(jetzt, NfEnde.LECKAGE, NfSperre.LECKAGE)
        if not e.pumpe_verfuegbar:
            return self._beenden(jetzt, NfEnde.PUMPE, NfSperre.PUMPE)
        if e.hoch is True:
            sperre = NfSperre.WIDERSPRUCH if e.niedrig is True else None
            return self._beenden(jetzt, NfEnde.UEBERLAUFSCHUTZ, sperre)
        if not e.freigabe and not self.hand_lauf:
            return self._beenden(jetzt, NfEnde.UNTERBROCHEN)
        if e.unterbrechen:
            return self._beenden(jetzt, NfEnde.UNTERBROCHEN)
        if e.niedrig is None:
            return self._beenden(jetzt, NfEnde.SENSOR)
        ende_spaetestens = self.lauf_start + einst.max_laufzeit
        if jetzt >= ende_spaetestens:
            if self.zustand is NfZustand.NACHLAUF or e.niedrig is False:
                return self._beenden(jetzt, NfEnde.VOLL)
            return self._beenden(jetzt, NfEnde.LAUFZEIT, NfSperre.LAUFZEIT)
        if self.zustand is NfZustand.LAEUFT and e.niedrig is False:
            if einst.nachlauf <= timedelta(0):
                return self._beenden(jetzt, NfEnde.VOLL)
            self.zustand = NfZustand.NACHLAUF
            self.nachlauf_bis = min(jetzt + einst.nachlauf, ende_spaetestens)
        if self.zustand is NfZustand.NACHLAUF and self.nachlauf_bis is not None:
            if jetzt >= self.nachlauf_bis:
                return self._beenden(jetzt, NfEnde.VOLL)
            return NfAktion(True, naechste_pruefung=self.nachlauf_bis)
        return NfAktion(True, naechste_pruefung=ende_spaetestens)
