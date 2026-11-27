"""Dauerzähler ohne Home Assistant: Sekunden je Tag, Woche, Monat und Jahr – mit Vorperiode.

Genutzt für die Beleuchtungsdauer: Wie viele Stunden war das Licht heute, diese
Woche, diesen Monat und dieses Jahr an – und wie viele waren es gestern, letzte
Woche usw.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any

from .energie import periodenbeginn, periodenschluessel

#: Perioden der Beleuchtungsdauer (in dieser Reihenfolge angezeigt)
DAUER_PERIODEN: tuple[str, ...] = ("tag", "woche", "monat", "jahr")


@dataclass
class Dauerperiode:
    """Summe einer Periode und Summe der Periode davor."""

    schluessel: str | None = None
    sekunden: float = 0.0
    vor_schluessel: str | None = None
    vor_sekunden: float | None = None


@dataclass
class Dauerzaehler:
    """Summiert Sekunden je Periode; die Perioden schalten von selbst weiter."""

    perioden: dict[str, Dauerperiode] = field(default_factory=lambda: {a: Dauerperiode() for a in DAUER_PERIODEN})
    gesamt_s: float = 0.0
    #: Erster gezählter Tag (für den Durchschnitt je Tag)
    seit: str | None = None

    def weiterschalten(self, jetzt: datetime) -> bool:
        """Abgelaufene Perioden abschließen (nur vorwärts); ``True``, wenn sich etwas geändert hat."""
        geaendert = False
        for art, periode in self.perioden.items():
            schluessel = periodenschluessel(art, jetzt)
            if periode.schluessel is not None and schluessel <= periode.schluessel:
                continue
            if periode.schluessel is not None:
                periode.vor_schluessel = periode.schluessel
                periode.vor_sekunden = periode.sekunden
            periode.schluessel = schluessel
            periode.sekunden = 0.0
            geaendert = True
        return geaendert

    def buchen(self, sekunden: float, zeitpunkt: datetime) -> None:
        """Sekunden in die Perioden buchen, zu denen ``zeitpunkt`` (Ortszeit) gehört.

        Gehört der Zeitpunkt schon zur vorigen Periode (z. B. kurz vor Mitternacht
        gemessen, aber erst danach gebucht), landet die Zeit dort.
        """
        self.weiterschalten(zeitpunkt)
        if sekunden <= 0:
            return
        if self.seit is None:
            self.seit = zeitpunkt.date().isoformat()
        self.gesamt_s += sekunden
        for art, periode in self.perioden.items():
            schluessel = periodenschluessel(art, zeitpunkt)
            if schluessel == periode.schluessel:
                periode.sekunden += sekunden
            elif schluessel == periode.vor_schluessel and periode.vor_sekunden is not None:
                periode.vor_sekunden += sekunden

    def periode(self, art: str) -> Dauerperiode:
        """Periode nach Art."""
        return self.perioden[art]

    def schnitt_pro_tag(self, art: str, jetzt: datetime) -> float | None:
        """Durchschnitt je vollem Tag der laufenden Periode (heute zählt noch nicht mit), in Sekunden."""
        if art == "tag":
            return None
        beginn = periodenbeginn(art, jetzt).date()
        if self.seit:
            beginn = max(beginn, date.fromisoformat(self.seit))
        tage = (jetzt.date() - beginn).days
        if tage <= 0:
            return None
        heute = self.perioden["tag"].sekunden if self.perioden["tag"].schluessel == periodenschluessel("tag", jetzt) else 0.0
        return max(0.0, self.perioden[art].sekunden - heute) / tage

    def als_dict(self) -> dict[str, Any]:
        """Zum Speichern."""
        return {
            "perioden": {
                art: {
                    "schluessel": p.schluessel,
                    "sekunden": round(p.sekunden, 1),
                    "vor_schluessel": p.vor_schluessel,
                    "vor_sekunden": None if p.vor_sekunden is None else round(p.vor_sekunden, 1),
                }
                for art, p in self.perioden.items()
            },
            "gesamt_s": round(self.gesamt_s, 1),
            "seit": self.seit,
        }

    @classmethod
    def aus_dict(cls, daten: dict[str, Any] | None) -> Dauerzaehler:
        """Gespeicherten Stand laden; Unbekanntes wird ignoriert."""
        zaehler = cls()
        if not isinstance(daten, dict):
            return zaehler
        zaehler.gesamt_s = float(daten.get("gesamt_s") or 0.0)
        zaehler.seit = daten.get("seit") if isinstance(daten.get("seit"), str) else None
        for art, werte in (daten.get("perioden") or {}).items():
            if art in zaehler.perioden and isinstance(werte, dict):
                vor = werte.get("vor_sekunden")
                zaehler.perioden[art] = Dauerperiode(
                    schluessel=werte.get("schluessel"),
                    sekunden=float(werte.get("sekunden") or 0.0),
                    vor_schluessel=werte.get("vor_schluessel"),
                    vor_sekunden=float(vor) if isinstance(vor, (int, float)) else None,
                )
        return zaehler

    @classmethod
    def aus_tageswert(cls, tag: str, sekunden: float) -> Dauerzaehler:
        """Mit der Licht-an-Zeit eines Tages beginnen (Übernahme aus Version 1.2)."""
        zaehler = cls()
        try:
            zeitpunkt = datetime.combine(date.fromisoformat(tag), time(12))
        except (TypeError, ValueError):
            return zaehler
        zaehler.buchen(sekunden, zeitpunkt)
        return zaehler
