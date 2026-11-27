"""Licht- und CO2-Zeitplan ohne Home Assistant: beliebig viele Zeiten je Tag, Dimmrampen."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, tzinfo
import re

#: Platzhalter im Plantext für den echten Sonnenauf- und -untergang
SA = "SA"
SU = "SU"

_ZEIT = r"(?:\d{1,2}[:.]\d{2}|SA|SU)"
_ABSCHNITT = re.compile(rf"^\s*({_ZEIT})\s*(?:-|–|—|bis)\s*({_ZEIT})\s*$", re.IGNORECASE)
_LEER = ("", "-", "–", "aus", "off", "keine", "none")


class PlanFehler(ValueError):
    """Ein Teil des Plantexts ist nicht lesbar (der Teil steht in ``args[0]``)."""


def _normal(wert: str) -> str:
    wert = wert.strip().upper().replace(".", ":")
    if wert in (SA, SU):
        return wert
    stunde, minute = (int(x) for x in wert.split(":"))
    if stunde > 24 or minute > 59 or (stunde == 24 and minute):
        raise PlanFehler(wert)
    return f"{stunde:02d}:{minute:02d}"


def _minuten(wert: str) -> int:
    stunde, minute = (int(x) for x in wert.split(":"))
    return stunde * 60 + minute


def plan_lesen(text: str | None) -> list[tuple[str, str]]:
    """„06:00–13:00, 15:00–23:30“ → ``[("06:00", "13:00"), ("15:00", "23:30")]``.

    Beliebig viele Abschnitte, getrennt durch Komma, Semikolon oder Zeilenumbruch;
    „SA“/„SU“ stehen für Sonnenauf- und -untergang, „24:00“ für Mitternacht am Ende.
    Leer oder „aus“ = den ganzen Tag aus.
    """
    if text is None or text.strip().lower() in _LEER:
        return []
    abschnitte: list[tuple[str, str]] = []
    for teil in re.split(r"[,;\n]+", text):
        if not teil.strip():
            continue
        treffer = _ABSCHNITT.match(teil)
        if not treffer:
            raise PlanFehler(teil.strip())
        try:
            von, bis = (_normal(x) for x in treffer.groups())
        except PlanFehler as err:
            raise PlanFehler(teil.strip()) from err
        if von == "24:00" or (SA not in (von, bis) and SU not in (von, bis) and _minuten(von) >= _minuten(bis)):
            raise PlanFehler(teil.strip())
        abschnitte.append((von, bis))
    return abschnitte


def plan_lesen_sicher(text: str | None) -> list[tuple[str, str]]:
    """Wie :func:`plan_lesen`, aber ein unlesbarer Plan ergibt „aus“ statt eines Fehlers."""
    try:
        return plan_lesen(text)
    except PlanFehler:
        return []


def plan_text(abschnitte: list[tuple[str, str]]) -> str:
    """Einheitliche Schreibweise: „06:00–13:00, 15:00–23:30“ (leer = aus)."""
    return ", ".join(f"{von}–{bis}" for von, bis in abschnitte)


def plan_aus_zeiten(an: str, aus: str, pause_von: str | None = None, pause_bis: str | None = None) -> str:
    """Alte Einstellung (an, aus, Mittagspause) als Plantext."""
    a, b = an[:5], aus[:5]
    if pause_von and pause_bis and a < pause_von[:5] < pause_bis[:5] < b:
        return f"{a}–{pause_von[:5]}, {pause_bis[:5]}–{b}"
    return f"{a}–{b}" if a < b else ""


def _zusammenfassen(perioden: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """Sortieren, leere Abschnitte weglassen, überlappende zusammenlegen."""
    ergebnis: list[tuple[datetime, datetime]] = []
    for von, bis in sorted(p for p in perioden if p[0] < p[1]):
        if ergebnis and von <= ergebnis[-1][1]:
            ergebnis[-1] = (ergebnis[-1][0], max(ergebnis[-1][1], bis))
        else:
            ergebnis.append((von, bis))
    return ergebnis


@dataclass(slots=True)
class Tagesplan:
    """Ein- und Ausschaltzeiten eines Tages (Ortszeit) – beliebig viele Abschnitte."""

    perioden: list[tuple[datetime, datetime]] = field(default_factory=list)
    werktag: bool = True

    def abschnitte(self) -> list[tuple[datetime, datetime]]:
        """Zeiten, in denen eingeschaltet ist."""
        return list(self.perioden)

    def enthaelt(self, jetzt: datetime) -> bool:
        """Ist ``jetzt`` eingeschaltet?"""
        return any(von <= jetzt < bis for von, bis in self.perioden)

    def verschoben(self, an: timedelta, aus: timedelta) -> Tagesplan:
        """Jedes Einschalten um ``an``, jedes Ausschalten um ``aus`` verschoben (z. B. CO2 vor dem Licht)."""
        return Tagesplan(_zusammenfassen([(von + an, bis + aus) for von, bis in self.perioden]), self.werktag)

    @property
    def dauer(self) -> timedelta:
        """Gesamte Einschaltdauer des Tages."""
        return sum((bis - von for von, bis in self.perioden), timedelta(0))


def ist_werktag(tag: date, werktag_sensor: bool | None = None) -> bool:
    """Werktag laut Sensor (z. B. Workday-Integration mit Feiertagen), sonst Mo–Fr."""
    if werktag_sensor is not None:
        return werktag_sensor
    return tag.weekday() < 5


def braucht_sonne(abschnitte: list[tuple[str, str]]) -> bool:
    """Kommen Sonnenauf- oder -untergang im Plan vor?"""
    return any(SA in abschnitt or SU in abschnitt for abschnitt in abschnitte)


def tagesplan(
    tag: date,
    zone: tzinfo,
    werktag: bool,
    abschnitte: list[tuple[str, str]],
    sonne: tuple[datetime | None, datetime | None] = (None, None),
    versatz_an: timedelta = timedelta(0),
    versatz_aus: timedelta = timedelta(0),
) -> Tagesplan:
    """Plan eines Tages; „SA“/„SU“ werden durch Sonnenauf-/-untergang plus Versatz ersetzt."""
    aufgang, untergang = sonne

    def zeitpunkt(wert: str) -> datetime | None:
        if wert == SA:
            return aufgang + versatz_an if aufgang else None
        if wert == SU:
            return untergang + versatz_aus if untergang else None
        stunde, minute = (int(x) for x in wert.split(":"))
        if stunde == 24:
            return datetime.combine(tag + timedelta(days=1), time(0, 0), tzinfo=zone)
        return datetime.combine(tag, time(stunde, minute), tzinfo=zone)

    perioden: list[tuple[datetime, datetime]] = []
    for von, bis in abschnitte:
        start, ende = zeitpunkt(von), zeitpunkt(bis)
        if start is not None and ende is not None:
            perioden.append((start, ende))
    return Tagesplan(_zusammenfassen(perioden), werktag)


def helligkeit(
    jetzt: datetime,
    plan: Tagesplan,
    maximum: float,
    rampe_auf: timedelta,
    rampe_ab: timedelta,
    rampe_zwischen: timedelta | None = None,
) -> float:
    """Soll-Helligkeit in %: immer gedimmt statt hart geschaltet.

    Das erste Einschalten des Tages dimmt mit dem Sonnenaufgang hoch, das letzte Ausschalten
    mit dem Sonnenuntergang herunter, alle Schaltpunkte dazwischen (Mittagspause, weitere
    Zyklen) mit ``rampe_zwischen``. Ist ein Abschnitt kürzer als seine Rampen, werden sie
    anteilig gekürzt.
    """
    zwischen = rampe_auf if rampe_zwischen is None else rampe_zwischen
    abschnitte = plan.abschnitte()
    for i, (von, bis) in enumerate(abschnitte):
        if not von <= jetzt < bis:
            continue
        dauer = bis - von
        auf = rampe_auf if i == 0 else zwischen
        ab = rampe_ab if i == len(abschnitte) - 1 else zwischen
        summe = auf + ab
        if summe > dauer and summe > timedelta(0):
            faktor = dauer / summe
            auf, ab = auf * faktor, ab * faktor
        anteil = 1.0
        if auf > timedelta(0) and jetzt < von + auf:
            anteil = (jetzt - von) / auf
        elif ab > timedelta(0) and jetzt > bis - ab:
            anteil = (bis - jetzt) / ab
        anteil = min(1.0, max(0.0, anteil))
        return max(1.0, round(maximum * anteil, 1))
    return 0.0


def tageskurve(
    plan: Tagesplan,
    tag: date,
    maximum: float,
    rampe_auf: timedelta,
    rampe_ab: timedelta,
    rampe_zwischen: timedelta | None = None,
) -> list[tuple[int, int]]:
    """Die Helligkeit eines Tages als Stützpunkte (Minute 0–1440, Prozent) – derselbe Verlauf wie :func:`helligkeit`.

    Für Lampen, die den Tag selbst fahren und zwischen den Punkten gleichmäßig dimmen (Sunriser-Tagesplaner).
    Minuten sind Uhrzeit (auch an Tagen mit Zeitumstellung), jede Rampe dauert mindestens eine Minute,
    Abschnitte unter zwei Minuten entfallen. Ein Tag ohne Licht ergibt ``[(0, 0)]``.
    """
    zwischen = rampe_auf if rampe_zwischen is None else rampe_zwischen
    hoch = int(min(100, max(1, round(maximum))))
    abschnitte = plan.abschnitte()

    def minute(zeitpunkt: datetime) -> float:
        if zeitpunkt.date() < tag:
            return 0.0
        if zeitpunkt.date() > tag:
            return 1440.0
        return zeitpunkt.hour * 60 + zeitpunkt.minute + zeitpunkt.second / 60

    punkte: list[tuple[int, int]] = []
    for i, (von, bis) in enumerate(abschnitte):
        auf = rampe_auf if i == 0 else zwischen
        ab = rampe_ab if i == len(abschnitte) - 1 else zwischen
        summe, dauer = auf + ab, bis - von
        if summe > dauer and summe > timedelta(0):
            faktor = dauer / summe
            auf, ab = auf * faktor, ab * faktor
        anfang, ende = round(minute(von)), round(minute(bis))
        if ende - anfang < 2:
            continue
        oben_ab = max(anfang + 1, round(minute(von + auf)))
        oben_bis = min(ende - 1, round(minute(bis - ab)))
        if oben_ab > oben_bis:
            oben_ab = oben_bis = (anfang + ende) // 2
        for punkt in ((anfang, 0), (oben_ab, hoch), (oben_bis, hoch), (ende, 0)):
            if punkte and punkte[-1][0] == punkt[0]:
                continue  # gleiche Minute (Rundung) – gleicher Wert
            punkte.append(punkt)
    return punkte or [(0, 0)]


def ueberblenden(von: float, nach: float, start: datetime, jetzt: datetime, dauer: timedelta) -> float:
    """Sanft von ``von`` nach ``nach`` über ``dauer`` (z. B. Licht von Hand an/aus)."""
    if dauer <= timedelta(0) or jetzt >= start + dauer:
        return nach
    anteil = max(0.0, (jetzt - start) / dauer)
    return round(von + (nach - von) * anteil, 1)


def naechste_grenze(jetzt: datetime, plaene: list[Tagesplan]) -> datetime | None:
    """Nächster Schaltzeitpunkt nach ``jetzt`` aus mehreren Tagesplänen."""
    kandidaten = [grenze for plan in plaene for abschnitt in plan.abschnitte() for grenze in abschnitt if grenze > jetzt]
    return min(kandidaten) if kandidaten else None


def co2_nach_ph(ph: float | None, ziel: float, hysterese: float, laeuft: bool | None) -> bool | None:
    """pH-Regelung: CO2 an über dem Ziel, aus unter Ziel − Hysterese; ``None`` ohne pH-Wert."""
    if ph is None:
        return None
    if laeuft:
        return ph > ziel - hysterese
    return ph > ziel
