"""Licht- und CO2-Zeitplan ohne Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo


@dataclass(slots=True)
class Zeitfenster:
    """Ein Ein-/Aus-Fenster an einem Tag (Ortszeit), optional mit Mittagspause."""

    an: datetime | None
    aus: datetime | None
    werktag: bool
    pause_von: datetime | None = None
    pause_bis: datetime | None = None

    @property
    def gueltig(self) -> bool:
        """Ein- vor Ausschalten?"""
        return self.an is not None and self.aus is not None and self.an < self.aus

    @property
    def mit_pause(self) -> bool:
        """Liegt eine Mittagspause sinnvoll innerhalb des Fensters?"""
        return (
            self.gueltig
            and self.pause_von is not None
            and self.pause_bis is not None
            and self.an < self.pause_von < self.pause_bis < self.aus  # type: ignore[operator]
        )

    def abschnitte(self) -> list[tuple[datetime, datetime]]:
        """Zeiten, in denen eingeschaltet ist (ein oder zwei Abschnitte)."""
        if not self.gueltig:
            return []
        assert self.an is not None and self.aus is not None
        if self.mit_pause:
            assert self.pause_von is not None and self.pause_bis is not None
            return [(self.an, self.pause_von), (self.pause_bis, self.aus)]
        return [(self.an, self.aus)]

    def enthaelt(self, jetzt: datetime) -> bool:
        """Liegt ``jetzt`` im Fenster (und nicht in der Pause)?"""
        return any(von <= jetzt < bis for von, bis in self.abschnitte())

    def verschoben(self, an: timedelta, aus: timedelta) -> Zeitfenster:
        """Fenster mit verschobenen Grenzen (z. B. CO2 vor dem Licht).

        Einschaltzeiten (auch das Ende der Pause) wandern um ``an``,
        Ausschaltzeiten (auch der Beginn der Pause) um ``aus``.
        """
        def plus(wert: datetime | None, versatz: timedelta) -> datetime | None:
            return None if wert is None else wert + versatz

        return Zeitfenster(
            plus(self.an, an),
            plus(self.aus, aus),
            self.werktag,
            plus(self.pause_von, aus),
            plus(self.pause_bis, an),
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
    pause: tuple[time, time] | None = None,
) -> Zeitfenster:
    """Fenster eines Tages aus festen Uhrzeiten (Pause: gleiche Zeiten = keine Pause)."""
    an = an_werktag if werktag else an_wochenende
    aus = aus_werktag if werktag else aus_wochenende
    return mit_pause(
        Zeitfenster(datetime.combine(tag, an, tzinfo=zone), datetime.combine(tag, aus, tzinfo=zone), werktag),
        tag, zone, pause,
    )


def mit_pause(
    fenster: Zeitfenster, tag: date, zone: tzinfo, pause: tuple[time, time] | None
) -> Zeitfenster:
    """Mittagspause eintragen, wenn sie gesetzt ist (Beginn vor Ende)."""
    if pause is None or pause[0] >= pause[1]:
        return fenster
    fenster.pause_von = datetime.combine(tag, pause[0], tzinfo=zone)
    fenster.pause_bis = datetime.combine(tag, pause[1], tzinfo=zone)
    return fenster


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
    """Soll-Helligkeit in % mit Sonnenaufgang (hochdimmen) und Sonnenuntergang (runterdimmen).

    Mit Mittagspause gilt das für beide Abschnitte: runter in die Pause, hoch danach.
    """
    for von, bis in fenster.abschnitte():
        if not von <= jetzt < bis:
            continue
        dauer = bis - von
        auf = min(rampe_auf, dauer / 2)
        ab = min(rampe_ab, dauer / 2)
        anteil = 1.0
        if auf > timedelta(0) and jetzt < von + auf:
            anteil = (jetzt - von) / auf
        elif ab > timedelta(0) and jetzt > bis - ab:
            anteil = (bis - jetzt) / ab
        anteil = min(1.0, max(0.0, anteil))
        return max(1.0, round(maximum * anteil, 1))
    return 0.0


def naechste_grenze(jetzt: datetime, fenster: list[Zeitfenster]) -> datetime | None:
    """Nächster Schaltzeitpunkt nach ``jetzt`` aus mehreren Fenstern."""
    kandidaten = [
        grenze
        for f in fenster
        for abschnitt in f.abschnitte()
        for grenze in abschnitt
        if grenze > jetzt
    ]
    return min(kandidaten) if kandidaten else None


def co2_nach_ph(ph: float | None, ziel: float, hysterese: float, laeuft: bool | None) -> bool | None:
    """pH-Regelung: CO2 an über dem Ziel, aus unter Ziel − Hysterese; ``None`` ohne pH-Wert."""
    if ph is None:
        return None
    if laeuft:
        return ph > ziel - hysterese
    return ph > ziel
