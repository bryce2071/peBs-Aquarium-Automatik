"""Licht- und CO2-Zeitplan ohne Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo


@dataclass(slots=True)
class Zeitfenster:
    """Ein Ein-/Aus-Fenster an einem Tag (Ortszeit)."""

    an: datetime | None
    aus: datetime | None
    werktag: bool

    @property
    def gueltig(self) -> bool:
        """Ein- vor Ausschalten?"""
        return self.an is not None and self.aus is not None and self.an < self.aus

    def enthaelt(self, jetzt: datetime) -> bool:
        """Liegt ``jetzt`` im Fenster?"""
        return self.gueltig and self.an <= jetzt < self.aus  # type: ignore[operator]

    def verschoben(self, an: timedelta, aus: timedelta) -> Zeitfenster:
        """Fenster mit verschobenen Grenzen (z. B. CO2 vor dem Licht)."""
        return Zeitfenster(
            None if self.an is None else self.an + an,
            None if self.aus is None else self.aus + aus,
            self.werktag,
        )


def ist_werktag(tag: date, werktag_sensor: bool | None = None) -> bool:
    """Werktag laut Sensor (z. B. Workday-Integration mit Feiertagen), sonst Mo–Fr."""
    if werktag_sensor is not None:
        return werktag_sensor
    return tag.weekday() < 5


def fenster_aus_uhrzeiten(
    tag: date,
    zone: tzinfo,
    werktag: bool,
    an_werktag: time,
    aus_werktag: time,
    an_wochenende: time,
    aus_wochenende: time,
) -> Zeitfenster:
    """Fenster eines Tages aus festen Uhrzeiten."""
    an = an_werktag if werktag else an_wochenende
    aus = aus_werktag if werktag else aus_wochenende
    return Zeitfenster(
        datetime.combine(tag, an, tzinfo=zone),
        datetime.combine(tag, aus, tzinfo=zone),
        werktag,
    )


def fenster_aus_sonne(
    sonnenaufgang: datetime | None,
    sonnenuntergang: datetime | None,
    werktag: bool,
    versatz_an: timedelta,
    versatz_aus: timedelta,
) -> Zeitfenster:
    """Fenster am echten Sonnenstand: Aufgang + Versatz bis Untergang + Versatz."""
    return Zeitfenster(
        None if sonnenaufgang is None else sonnenaufgang + versatz_an,
        None if sonnenuntergang is None else sonnenuntergang + versatz_aus,
        werktag,
    )


def helligkeit(
    jetzt: datetime,
    fenster: Zeitfenster,
    maximum: float,
    rampe_auf: timedelta,
    rampe_ab: timedelta,
) -> float:
    """Soll-Helligkeit in % mit Sonnenaufgang (hochdimmen) und Sonnenuntergang (runterdimmen)."""
    if not fenster.enthaelt(jetzt):
        return 0.0
    assert fenster.an is not None and fenster.aus is not None
    dauer = fenster.aus - fenster.an
    rampe_auf = min(rampe_auf, dauer / 2)
    rampe_ab = min(rampe_ab, dauer / 2)
    anteil = 1.0
    if rampe_auf > timedelta(0) and jetzt < fenster.an + rampe_auf:
        anteil = (jetzt - fenster.an) / rampe_auf
    elif rampe_ab > timedelta(0) and jetzt > fenster.aus - rampe_ab:
        anteil = (fenster.aus - jetzt) / rampe_ab
    anteil = min(1.0, max(0.0, anteil))
    return max(1.0, round(maximum * anteil, 1))


def naechste_grenze(jetzt: datetime, fenster: list[Zeitfenster]) -> datetime | None:
    """Nächster Schaltzeitpunkt nach ``jetzt`` aus mehreren Fenstern."""
    kandidaten = [
        grenze
        for f in fenster
        if f.gueltig
        for grenze in (f.an, f.aus)
        if grenze is not None and grenze > jetzt
    ]
    return min(kandidaten) if kandidaten else None


def co2_nach_ph(ph: float | None, ziel: float, hysterese: float, laeuft: bool | None) -> bool | None:
    """pH-Regelung: CO2 an über dem Ziel, aus unter Ziel − Hysterese; ``None`` ohne pH-Wert."""
    if ph is None:
        return None
    if laeuft:
        return ph > ziel - hysterese
    return ph > ziel
