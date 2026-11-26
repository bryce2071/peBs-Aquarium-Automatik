"""Pflege ohne Home Assistant: Filterreinigung, Düngerverbrauch, Zeitangaben als Text."""

from __future__ import annotations

from datetime import date, timedelta


def naechste_reinigung(zuletzt: date | None, intervall_tage: float = 0, intervall_monate: float = 0) -> date | None:
    """Fälligkeitsdatum der nächsten Filterreinigung (Zyklus in Tagen oder Monaten)."""
    if zuletzt is None:
        return None
    if intervall_monate > 0:
        return plus_monate(zuletzt, round(intervall_monate))
    if intervall_tage <= 0:
        return None
    return zuletzt + timedelta(days=round(intervall_tage))


def plus_monate(datum: date, monate: int) -> date:
    """Datum plus ganze Monate (31. Januar + 1 Monat = 28./29. Februar)."""
    jahr = datum.year + (datum.month - 1 + monate) // 12
    monat = (datum.month - 1 + monate) % 12 + 1
    return date(jahr, monat, min(datum.day, _letzter_tag(jahr, monat)))


def naechste_matte(matten: dict[int, date | None]) -> int | None:
    """Welche Filtermatte als Nächstes dran ist: nie gereinigte zuerst, sonst die am längsten nicht gereinigte."""
    if not matten:
        return None
    return min(matten, key=lambda n: (matten[n] is not None, matten[n] or date.min, n))


def tage_bis(ziel: date | None, heute: date) -> int | None:
    """Tage bis zum Datum (negativ = überfällig)."""
    if ziel is None:
        return None
    return (ziel - heute).days


def monate_zwischen(von: date, bis: date) -> tuple[int, int]:
    """Ganze Kalendermonate und Resttage von ``von`` bis ``bis`` (bis >= von)."""
    monate = (bis.year - von.year) * 12 + (bis.month - von.month)
    if bis.day < von.day:
        monate -= 1
    if monate <= 0:
        return 0, (bis - von).days
    jahr = von.year + (von.month - 1 + monate) // 12
    monat = (von.month - 1 + monate) % 12 + 1
    tag = min(von.day, _letzter_tag(jahr, monat))
    return monate, (bis - date(jahr, monat, tag)).days


def _letzter_tag(jahr: int, monat: int) -> int:
    if monat == 12:
        return 31
    return (date(jahr, monat + 1, 1) - timedelta(days=1)).day


_WOERTER = {
    "de": {
        "tag": ("Tag", "Tagen", "Tage"),
        "woche": ("Woche", "Wochen", "Wochen"),
        "monat": ("Monat", "Monaten", "Monate"),
        "heute": "heute",
        "morgen": "morgen",
        "gestern_ueberfaellig": "seit gestern überfällig",
        "in": "in {dauer}",
        "ueberfaellig": "seit {dauer} überfällig",
        "und": " und ",
    },
    "en": {
        "tag": ("day", "days", "days"),
        "woche": ("week", "weeks", "weeks"),
        "monat": ("month", "months", "months"),
        "heute": "today",
        "morgen": "tomorrow",
        "gestern_ueberfaellig": "overdue since yesterday",
        "in": "in {dauer}",
        "ueberfaellig": "overdue for {dauer}",
        "und": " and ",
    },
}


def _woerter(sprache: str) -> dict:
    return _WOERTER["de" if sprache.startswith("de") else "en"]


def _menge(anzahl: int, wort: tuple[str, str, str], dativ: bool) -> str:
    if anzahl == 1:
        return f"1 {wort[0]}"
    return f"{anzahl} {wort[1] if dativ else wort[2]}"


def dauer_in_worten(von: date, bis: date, sprache: str = "de", dativ: bool = True) -> str:
    """Abstand zweier Daten in Worten, z. B. „2 Wochen und 3 Tagen“, „1 Monat und 2 Wochen“."""
    w = _woerter(sprache)
    tage = (bis - von).days
    monate, rest = monate_zwischen(von, bis)
    teile: list[str] = []
    if monate > 0:
        teile.append(_menge(monate, w["monat"], dativ))
        if rest >= 7:
            teile.append(_menge(rest // 7, w["woche"], dativ))
        elif rest > 0:
            teile.append(_menge(rest, w["tag"], dativ))
    elif tage >= 7:
        teile.append(_menge(tage // 7, w["woche"], dativ))
        if tage % 7:
            teile.append(_menge(tage % 7, w["tag"], dativ))
    else:
        teile.append(_menge(tage, w["tag"], dativ))
    return w["und"].join(teile)


def faelligkeit_text(ziel: date | None, heute: date, sprache: str = "de") -> str | None:
    """„heute“, „morgen“, „in 2 Wochen und 3 Tagen“, „seit 4 Tagen überfällig“ …"""
    if ziel is None:
        return None
    w = _woerter(sprache)
    tage = (ziel - heute).days
    if tage == 0:
        return w["heute"]
    if tage == 1:
        return w["morgen"]
    if tage == -1:
        return w["gestern_ueberfaellig"]
    if tage > 0:
        return w["in"].format(dauer=dauer_in_worten(heute, ziel, sprache))
    return w["ueberfaellig"].format(dauer=dauer_in_worten(ziel, heute, sprache))


class Tagesverlauf:
    """Tagessummen der letzten Tage (z. B. Dünger in ml), für Durchschnitt und Reichweite."""

    def __init__(self, tage: dict[str, float] | None = None, aufbewahren: int = 30) -> None:
        """Mit gespeicherten Tagessummen beginnen."""
        self.tage: dict[str, float] = dict(tage or {})
        self.aufbewahren = aufbewahren

    def buchen(self, menge: float, heute: date) -> None:
        """Menge zum heutigen Tag addieren und Altes vergessen."""
        if menge <= 0:
            return
        schluessel = heute.isoformat()
        self.tage[schluessel] = self.tage.get(schluessel, 0.0) + menge
        grenze = (heute - timedelta(days=self.aufbewahren)).isoformat()
        for alt in [tag for tag in self.tage if tag < grenze]:
            del self.tage[alt]

    def heute(self, heute: date) -> float:
        """Summe von heute."""
        return self.tage.get(heute.isoformat(), 0.0)

    def mittel_pro_tag(self, heute: date, tage: int = 7) -> float | None:
        """Durchschnitt pro Tag über die letzten vollen ``tage`` Tage (ohne heute).

        Ohne Verlauf (``None``) lässt sich keine Reichweite schätzen.
        """
        erster = heute - timedelta(days=tage)
        werte = [
            menge
            for schluessel, menge in self.tage.items()
            if erster.isoformat() <= schluessel < heute.isoformat()
        ]
        if not werte:
            return None
        bekannte_tage = min(tage, max(1, (heute - date.fromisoformat(min(
            s for s in self.tage if s >= erster.isoformat()
        ))).days))
        return sum(werte) / bekannte_tage


def reichweite_tage(rest_ml: float | None, mittel_ml_tag: float | None) -> float | None:
    """Wie viele Tage reicht der Rest beim bisherigen Verbrauch?"""
    if rest_ml is None or mittel_ml_tag is None or mittel_ml_tag <= 0:
        return None
    return max(0.0, rest_ml / mittel_ml_tag)
