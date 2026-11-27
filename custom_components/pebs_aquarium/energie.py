"""Energie- und Kostenzählung ohne Home Assistant.

Ein ``Zaehlwerk`` summiert kWh und Euro gesamt sowie je Stunde, Tag, Monat und
Jahr. ``Differenz`` macht aus Zählerständen Zuwächse, ``Integrator`` aus
Leistung (W) Energie (kWh).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .const import PERIODEN

#: Längste Lücke, die beim Aufintegrieren der Leistung überbrückt wird.
MAX_LUECKE = timedelta(minutes=15)


def periodenschluessel(art: str, jetzt: datetime) -> str:
    """Schlüssel der laufenden Periode in Ortszeit, z. B. ``2026-11-26`` für „tag“, ``2026-W48`` für „woche“.

    Die Schlüssel lassen sich als Text vergleichen: ein späterer Zeitraum ist immer „größer“.
    """
    if art == "stunde":
        return jetzt.strftime("%Y-%m-%dT%H")
    if art == "tag":
        return jetzt.strftime("%Y-%m-%d")
    if art == "woche":
        jahr, woche, _ = jetzt.isocalendar()
        return f"{jahr}-W{woche:02d}"
    if art == "monat":
        return jetzt.strftime("%Y-%m")
    return jetzt.strftime("%Y")


def periodenbeginn(art: str, jetzt: datetime) -> datetime:
    """Beginn der laufenden Periode in Ortszeit (die Woche beginnt am Montag)."""
    beginn = jetzt.replace(minute=0, second=0, microsecond=0)
    if art in ("tag", "woche", "monat", "jahr"):
        beginn = beginn.replace(hour=0)
    if art == "woche":
        return beginn - timedelta(days=jetzt.weekday())
    if art in ("monat", "jahr"):
        beginn = beginn.replace(day=1)
    if art == "jahr":
        beginn = beginn.replace(month=1)
    return beginn


@dataclass
class Periode:
    """Summe einer Periode und Wert der Vorperiode."""

    schluessel: str | None = None
    kwh: float = 0.0
    eur: float = 0.0
    vor_schluessel: str | None = None
    vor_kwh: float | None = None
    vor_eur: float | None = None


@dataclass
class Zaehlwerk:
    """Energie und Kosten eines Verbrauchers."""

    kwh: float = 0.0
    eur: float = 0.0
    perioden: dict[str, Periode] = field(default_factory=lambda: {art: Periode() for art in PERIODEN})
    laufzeit_tag: str | None = None
    laufzeit_s: float = 0.0

    def weiterschalten(self, jetzt: datetime) -> bool:
        """Abgelaufene Perioden abschließen; ``True``, wenn sich etwas geändert hat."""
        geaendert = False
        for art, periode in self.perioden.items():
            schluessel = periodenschluessel(art, jetzt)
            if periode.schluessel == schluessel:
                continue
            if periode.schluessel is not None:
                periode.vor_schluessel = periode.schluessel
                periode.vor_kwh = periode.kwh
                periode.vor_eur = periode.eur
            periode.schluessel = schluessel
            periode.kwh = 0.0
            periode.eur = 0.0
            geaendert = True
        heute = periodenschluessel("tag", jetzt)
        if self.laufzeit_tag != heute:
            self.laufzeit_tag = heute
            self.laufzeit_s = 0.0
            geaendert = True
        return geaendert

    def buchen(self, kwh: float, preis: float | None, jetzt: datetime) -> float:
        """Energie mit dem aktuellen Preis buchen; gibt die Kosten zurück."""
        self.weiterschalten(jetzt)
        if kwh <= 0:
            return 0.0
        eur = kwh * preis if preis is not None and preis > 0 else 0.0
        self.kwh += kwh
        self.eur += eur
        for periode in self.perioden.values():
            periode.kwh += kwh
            periode.eur += eur
        return eur

    def laufzeit_buchen(self, sekunden: float, jetzt: datetime) -> None:
        """Einschaltdauer von heute erhöhen."""
        self.weiterschalten(jetzt)
        if sekunden > 0:
            self.laufzeit_s += sekunden

    def periode(self, art: str) -> Periode:
        """Periode nach Art."""
        return self.perioden[art]

    def als_dict(self) -> dict[str, Any]:
        """Zum Speichern."""
        return asdict(self)

    @classmethod
    def aus_dict(cls, daten: dict[str, Any] | None) -> Zaehlwerk:
        """Gespeicherten Stand laden; Unbekanntes wird ignoriert."""
        zaehlwerk = cls()
        if not isinstance(daten, dict):
            return zaehlwerk
        zaehlwerk.kwh = float(daten.get("kwh") or 0.0)
        zaehlwerk.eur = float(daten.get("eur") or 0.0)
        zaehlwerk.laufzeit_tag = daten.get("laufzeit_tag")
        zaehlwerk.laufzeit_s = float(daten.get("laufzeit_s") or 0.0)
        for art, werte in (daten.get("perioden") or {}).items():
            if art in zaehlwerk.perioden and isinstance(werte, dict):
                zaehlwerk.perioden[art] = Periode(
                    schluessel=werte.get("schluessel"),
                    kwh=float(werte.get("kwh") or 0.0),
                    eur=float(werte.get("eur") or 0.0),
                    vor_schluessel=werte.get("vor_schluessel"),
                    vor_kwh=werte.get("vor_kwh"),
                    vor_eur=werte.get("vor_eur"),
                )
        return zaehlwerk


class Differenz:
    """Zählerstände in Zuwächse umrechnen.

    * Erster Wert: nur merken.
    * Rückgang um mehr als 10 %: Zähler wurde zurückgesetzt (z. B. Tageszähler) –
      der neue Stand zählt als Zuwachs.
    * Kleiner Rückgang: Messzittern, alter Stand bleibt maßgeblich.
    * Unplausibel großer Sprung: ignorieren und neu aufsetzen.
    """

    def __init__(self, max_sprung: float | None = None, letzter: float | None = None) -> None:
        """Optional mit gespeichertem Stand beginnen."""
        self.max_sprung = max_sprung
        self.letzter = letzter

    def neuer_wert(self, wert: float | None) -> float:
        """Neuen Zählerstand verarbeiten und den Zuwachs liefern."""
        if wert is None:
            return 0.0
        if self.letzter is None:
            self.letzter = wert
            return 0.0
        unterschied = wert - self.letzter
        if unterschied >= 0:
            self.letzter = wert
            if self.max_sprung is not None and unterschied > self.max_sprung:
                return 0.0
            return unterschied
        if wert <= self.letzter * 0.9:
            self.letzter = wert
            if wert < 0 or (self.max_sprung is not None and wert > self.max_sprung):
                return 0.0
            return wert
        return 0.0


class Integrator:
    """Leistung über die Zeit aufsummieren (Rechteckregel)."""

    def __init__(self) -> None:
        """Ohne Leistung beginnen."""
        self.leistung_w: float = 0.0
        self.seit: datetime | None = None

    def fortschreiben(self, jetzt: datetime) -> float:
        """kWh seit dem letzten Aufruf mit der bisherigen Leistung."""
        if self.seit is None:
            self.seit = jetzt
            return 0.0
        dauer = jetzt - self.seit
        self.seit = jetzt
        if dauer <= timedelta(0):
            return 0.0
        dauer = min(dauer, MAX_LUECKE)
        return self.leistung_w * dauer.total_seconds() / 3_600_000.0

    def setzen(self, leistung_w: float | None, jetzt: datetime) -> float:
        """Bis jetzt aufsummieren, dann die neue Leistung übernehmen."""
        kwh = self.fortschreiben(jetzt)
        self.leistung_w = max(0.0, leistung_w or 0.0)
        return kwh
