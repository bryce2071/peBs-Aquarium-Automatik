"""Wassertemperatur ohne Home Assistant: Plausibilität, Regelung, Prognose.

Hier steckt die Logik, die Heizstab und Kühlung schaltet. Sie ist bewusst frei
von Home-Assistant-Aufrufen, damit sie sich vollständig testen lässt.
"""

from __future__ import annotations

import math

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from .hilfen import als_zahl

#: Wärmekapazität von Wasser: so viele Wh braucht 1 Liter für 1 Kelvin.
WH_PRO_LITER_UND_KELVIN = 1.163


class Modus(StrEnum):
    """Betriebsart von Heizstab bzw. Kühlung."""

    AUTOMATIK = "automatik"
    EIN = "ein"
    AUS = "aus"


class Status(StrEnum):
    """Zustand der Temperaturregelung."""

    SENSORSTOERUNG = "sensorstoerung"
    WARTUNG = "wartung"
    LECKAGE = "leckage"
    PRUEFUNG = "pruefung"
    HEIZT = "heizt"
    KUEHLT = "kuehlt"
    WARTET = "wartet"
    ZU_KALT = "zu_kalt"
    ZU_WARM = "zu_warm"
    OK = "ok"


class Grund(StrEnum):
    """Warum die Regelung so entschieden hat."""

    SENSORAUSFALL = "sensorausfall"
    WARTUNG = "wartung"
    LECKAGE = "leckage"
    MESSWERT_FEHLT = "messwert_fehlt"
    UNTER_MIN = "unter_min"
    UEBER_MAX = "ueber_max"
    ZIEL_ERREICHT = "ziel_erreicht"
    WECHSELSPERRE = "wechselsperre"
    HOECHSTTEMPERATUR = "hoechsttemperatur"
    MINDESTTEMPERATUR = "mindesttemperatur"
    MANUELL_EIN = "manuell_ein"
    MANUELL_AUS = "manuell_aus"
    IM_BEREICH = "im_bereich"
    NICHT_EINGERICHTET = "nicht_eingerichtet"


class Verwurf(StrEnum):
    """Warum ein Messwert nicht übernommen wurde."""

    NICHT_VERFUEGBAR = "nicht_verfuegbar"
    AUSSERHALB = "ausserhalb"
    RAUM = "raum"
    SPRUNG = "sprung"
    VERALTET = "veraltet"


# ----------------------------------------------------------------------
# Plausibilitätsprüfung


@dataclass(slots=True)
class Messwert:
    """Ergebnis der Prüfung eines Temperatursensors."""

    wert: float | None
    """Nutzbarer Wert. Bei einem verdächtigen Sprung der letzte gültige Wert."""
    verwurf: Verwurf | None = None
    """Warum der aktuelle Rohwert (noch) nicht übernommen wurde."""
    neu_verworfen: bool = False
    """Ein neuer Rohwert wurde eben verworfen – protokollieren und neuen Wert anfordern."""
    roh: float | None = None

    @property
    def gueltig(self) -> bool:
        """Gibt es einen nutzbaren Wert?"""
        return self.wert is not None


class Temperaturfilter:
    """Verwirft unmögliche Werte und Sprünge, bis sie bestätigt sind.

    * Werte außerhalb von ``minimum``…``maximum`` sind ungültig.
    * Weicht ein Wert stärker als ``raum_abweichung`` von der Raumtemperatur ab, ist er ungültig.
    * Springt ein Wert um mehr als ``max_sprung`` gegenüber dem letzten gültigen Wert,
      bleibt der alte Wert in Gebrauch. Der neue gilt erst, wenn ein zweiter, eigener
      Messwert ihn bestätigt (± ``toleranz``) oder er ``bestaetigung`` lang unwidersprochen bleibt.
    """

    def __init__(
        self,
        minimum: float,
        maximum: float,
        max_sprung: float,
        bestaetigung: timedelta,
        toleranz: float,
    ) -> None:
        """Grenzen festlegen."""
        self.minimum = minimum
        self.maximum = maximum
        self.max_sprung = max_sprung
        self.bestaetigung = bestaetigung
        self.toleranz = toleranz
        self.akzeptiert: float | None = None
        self.kandidat: float | None = None
        self.kandidat_seit: datetime | None = None
        self.verworfen: dict[str, object] | None = None
        self._letzte_messung: tuple[str, datetime | None] | None = None

    def pruefen(
        self,
        roh: object,
        gemessen: datetime | None,
        jetzt: datetime,
        *,
        raum: float | None = None,
        raum_abweichung: float = 0.0,
        veraltet: bool = False,
    ) -> Messwert:
        """Rohwert prüfen. ``gemessen`` unterscheidet neue Messungen von Wiederholungen."""
        wert = als_zahl(roh)
        kennung = (str(roh), gemessen)
        neu = kennung != self._letzte_messung
        self._letzte_messung = kennung
        if wert is None:
            return Messwert(None, Verwurf.NICHT_VERFUEGBAR)
        if veraltet:
            return Messwert(None, Verwurf.VERALTET, roh=wert)
        grund: Verwurf | None = None
        if not self.minimum <= wert <= self.maximum:
            grund = Verwurf.AUSSERHALB
        elif raum is not None and raum_abweichung > 0 and abs(wert - raum) > raum_abweichung:
            grund = Verwurf.RAUM
        if grund is not None:
            if neu:
                self._merken(wert, grund, jetzt)
            return Messwert(None, grund, neu_verworfen=neu, roh=wert)
        if self.akzeptiert is None or abs(wert - self.akzeptiert) <= self.max_sprung + 1e-9:
            return self._annehmen(wert)
        # Verdächtiger Sprung
        if self.kandidat is not None and abs(wert - self.kandidat) <= self.toleranz + 1e-9:
            bestaetigt_durch_zeit = (
                self.kandidat_seit is not None and jetzt - self.kandidat_seit >= self.bestaetigung
            )
            if neu or bestaetigt_durch_zeit:
                return self._annehmen(wert)
            return Messwert(self.akzeptiert, Verwurf.SPRUNG, roh=wert)
        self.kandidat = wert
        self.kandidat_seit = jetzt
        self._merken(wert, Verwurf.SPRUNG, jetzt)
        return Messwert(self.akzeptiert, Verwurf.SPRUNG, neu_verworfen=True, roh=wert)

    def _annehmen(self, wert: float) -> Messwert:
        self.akzeptiert = wert
        self.kandidat = None
        self.kandidat_seit = None
        return Messwert(wert, roh=wert)

    def _merken(self, wert: float, grund: Verwurf, jetzt: datetime) -> None:
        self.verworfen = {"wert": wert, "grund": grund.value, "zeit": jetzt.isoformat()}


@dataclass(slots=True)
class Lage:
    """Zusammengefasste Wassertemperatur aus einem oder zwei Sensoren."""

    anzeige: float | None
    heizen: float | None
    """Maßgeblich fürs Heizen: die wärmere Messung (Heizstab geht eher aus)."""
    kuehlen: float | None
    """Maßgeblich fürs Kühlen: die kältere Messung (Lüfter geht eher aus)."""
    quelle: str
    abweichung: float | None = None
    uneinig: bool = False


def kombinieren(m1: Messwert, m2: Messwert | None, max_abweichung: float) -> Lage:
    """Beide Sensoren zusammenführen; fällt einer aus, übernimmt der andere."""
    w1 = m1.wert
    w2 = m2.wert if m2 is not None else None
    if w1 is not None and w2 is not None:
        abweichung = round(abs(w1 - w2), 2)
        return Lage(
            anzeige=w1,
            heizen=max(w1, w2),
            kuehlen=min(w1, w2),
            quelle="beide",
            abweichung=abweichung,
            uneinig=max_abweichung > 0 and abweichung > max_abweichung,
        )
    if w1 is not None:
        return Lage(w1, w1, w1, "sensor_1")
    if w2 is not None:
        return Lage(w2, w2, w2, "sensor_2")
    return Lage(None, None, None, "keine")


# ----------------------------------------------------------------------
# Regelung


@dataclass(slots=True)
class Grenzen:
    """Einstellbare Temperaturgrenzen."""

    t_min: float
    t_max: float
    hyst_heizen: float
    hyst_kuehlen: float


def grenzen_gueltig(grenzen: Grenzen, totzone: float) -> bool:
    """Liegt zwischen „Heizen aus“ und „Kühlen ab“ mindestens die Totzone?"""
    heizen_aus = grenzen.t_min + grenzen.hyst_heizen
    kuehlen_aus = grenzen.t_max - grenzen.hyst_kuehlen
    return heizen_aus + totzone <= kuehlen_aus + 1e-9


@dataclass(slots=True)
class Eingabe:
    """Alles, was die Regelung für eine Entscheidung braucht."""

    lage: Lage
    grenzen: Grenzen
    ausfall: bool = False
    """Sensorausfall bestätigt: Heizstab und Kühlung aus."""
    halten: bool = False
    """Messwert fehlt erst kurz: nichts umschalten."""
    wartung: bool = False
    leckage: bool = False
    heiz_vorhanden: bool = True
    kuehl_vorhanden: bool = True
    heiz_modus: Modus = Modus.AUTOMATIK
    kuehl_modus: Modus = Modus.AUTOMATIK
    heiz_an: bool | None = None
    kuehl_an: bool | None = None
    heiz_gesperrt: bool = False
    """Von außen erzwungen aus (z. B. bei Leckage)."""
    kuehl_gesperrt: bool = False
    heiz_wechselsperre: bool = False
    """Kühlung lief eben erst – Heizstab wartet."""
    kuehl_wechselsperre: bool = False
    """Heizstab lief eben erst – Kühlung wartet."""
    notfall_abstand: float = 1.0
    """So weit jenseits der Grenze wird die Wechselsperre übergangen."""


@dataclass(slots=True)
class Entscheidung:
    """Soll-Zustände (``None`` = nicht anfassen) und Status."""

    heizen: bool | None
    kuehlen: bool | None
    status: Status
    grund: Grund
    heiz_grund: Grund | None = None
    kuehl_grund: Grund | None = None


def _aus_wenn(vorhanden: bool) -> bool | None:
    return False if vorhanden else None


def _heizen(e: Eingabe, t: float) -> tuple[bool | None, Grund, bool]:
    """Soll des Heizstabs, Grund, und ob die Wechselsperre blockiert."""
    g = e.grenzen
    if not e.heiz_vorhanden:
        return None, Grund.NICHT_EINGERICHTET, False
    if e.heiz_gesperrt:
        return False, Grund.LECKAGE, False
    if e.heiz_modus is Modus.AUS:
        return False, Grund.MANUELL_AUS, False
    if t >= g.t_max:
        return False, Grund.HOECHSTTEMPERATUR, False
    if e.heiz_modus is Modus.EIN:
        return True, Grund.MANUELL_EIN, False
    if e.heiz_an:
        if t >= g.t_min + g.hyst_heizen - 1e-9:
            return False, Grund.ZIEL_ERREICHT, False
        return True, Grund.UNTER_MIN, False
    if t < g.t_min:
        if e.heiz_wechselsperre and t >= g.t_min - e.notfall_abstand:
            return False, Grund.WECHSELSPERRE, True
        return True, Grund.UNTER_MIN, False
    return False, Grund.IM_BEREICH, False


def _kuehlen(e: Eingabe, t: float) -> tuple[bool | None, Grund, bool]:
    """Soll der Kühlung, Grund, und ob die Wechselsperre blockiert."""
    g = e.grenzen
    if not e.kuehl_vorhanden:
        return None, Grund.NICHT_EINGERICHTET, False
    if e.kuehl_gesperrt:
        return False, Grund.LECKAGE, False
    if e.kuehl_modus is Modus.AUS:
        return False, Grund.MANUELL_AUS, False
    if t <= g.t_min:
        return False, Grund.MINDESTTEMPERATUR, False
    if e.kuehl_modus is Modus.EIN:
        return True, Grund.MANUELL_EIN, False
    if e.kuehl_an:
        if t <= g.t_max - g.hyst_kuehlen + 1e-9:
            return False, Grund.ZIEL_ERREICHT, False
        return True, Grund.UEBER_MAX, False
    if t > g.t_max:
        if e.kuehl_wechselsperre and t <= g.t_max + e.notfall_abstand:
            return False, Grund.WECHSELSPERRE, True
        return True, Grund.UEBER_MAX, False
    return False, Grund.IM_BEREICH, False


def entscheiden(e: Eingabe) -> Entscheidung:
    """Heizstab und Kühlung so schalten, dass sie sich nie in die Quere kommen.

    Reihenfolge: Sensorausfall → Wartung → fehlender Messwert → Regeln je Gerät
    → gegenseitiger Ausschluss.
    """
    if e.ausfall:
        return Entscheidung(
            _aus_wenn(e.heiz_vorhanden), _aus_wenn(e.kuehl_vorhanden),
            Status.SENSORSTOERUNG, Grund.SENSORAUSFALL,
        )
    if e.wartung:
        return Entscheidung(
            _aus_wenn(e.heiz_vorhanden), _aus_wenn(e.kuehl_vorhanden),
            Status.WARTUNG, Grund.WARTUNG,
        )
    if e.lage.heizen is None or e.lage.kuehlen is None or e.lage.anzeige is None:
        if e.halten:
            return Entscheidung(None, None, Status.PRUEFUNG, Grund.MESSWERT_FEHLT)
        return Entscheidung(
            _aus_wenn(e.heiz_vorhanden), _aus_wenn(e.kuehl_vorhanden),
            Status.SENSORSTOERUNG, Grund.SENSORAUSFALL,
        )

    heizen, heiz_grund, heiz_blockiert = _heizen(e, e.lage.heizen)
    kuehlen, kuehl_grund, kuehl_blockiert = _kuehlen(e, e.lage.kuehlen)

    if heizen and kuehlen:
        # Kann nur bei Handbetrieb vorkommen – nie beide gleichzeitig.
        mitte = (e.grenzen.t_min + e.grenzen.t_max) / 2
        if e.heiz_modus is Modus.EIN and e.kuehl_modus is not Modus.EIN:
            kuehlen, kuehl_grund = False, Grund.MANUELL_EIN
        elif e.kuehl_modus is Modus.EIN and e.heiz_modus is not Modus.EIN:
            heizen, heiz_grund = False, Grund.MANUELL_EIN
        elif e.lage.anzeige < mitte:
            kuehlen, kuehl_grund = False, Grund.MANUELL_EIN
        else:
            heizen, heiz_grund = False, Grund.MANUELL_EIN

    t = e.lage.anzeige
    if e.leckage:
        status, grund = Status.LECKAGE, Grund.LECKAGE
    elif heizen:
        status, grund = Status.HEIZT, heiz_grund
    elif kuehlen:
        status, grund = Status.KUEHLT, kuehl_grund
    elif heiz_blockiert or kuehl_blockiert:
        status, grund = Status.WARTET, Grund.WECHSELSPERRE
    elif t < e.grenzen.t_min:
        status, grund = Status.ZU_KALT, heiz_grund
    elif t > e.grenzen.t_max:
        status, grund = Status.ZU_WARM, kuehl_grund
    else:
        status, grund = Status.OK, Grund.IM_BEREICH
    return Entscheidung(heizen, kuehlen, status, grund, heiz_grund, kuehl_grund)


# ----------------------------------------------------------------------
# Aufheizen: Prognose, Lernen, Wirkung


def theoretische_rate(watt: float, liter: float) -> float | None:
    """Erwärmung in K/h ohne Wärmeverluste (Leistung / Wärmekapazität)."""
    if watt <= 0 or liter <= 0:
        return None
    return watt / (liter * WH_PRO_LITER_UND_KELVIN)


def aufheizdauer_min(t_jetzt: float, ziel: float, rate_k_h: float | None) -> float | None:
    """Minuten bis zum Ziel; ``None`` ohne bekannte Rate."""
    if ziel <= t_jetzt:
        return 0.0
    if rate_k_h is None or rate_k_h <= 0:
        return None
    return (ziel - t_jetzt) / rate_k_h * 60.0


class Heizphase:
    """Beobachtet eine Heizphase: Rate lernen und erkennen, ob der Heizstab wirkt."""

    def __init__(self) -> None:
        """Keine Phase aktiv."""
        self.start: datetime | None = None
        self.t_start: float | None = None
        self.unwirksam = False

    @property
    def aktiv(self) -> bool:
        """Läuft gerade eine Phase?"""
        return self.start is not None

    def beginnen(self, jetzt: datetime, t: float | None) -> None:
        """Heizstab wurde eingeschaltet."""
        self.start = jetzt
        self.t_start = t
        self.unwirksam = False

    def temperatur(self, t: float | None) -> None:
        """Startwert nachtragen, falls beim Einschalten noch keiner da war."""
        if self.start is not None and self.t_start is None:
            self.t_start = t

    def beenden(self, jetzt: datetime, t: float | None) -> float | None:
        """Heizstab aus: gemessene Rate in K/h, wenn die Phase aussagekräftig war."""
        rate: float | None = None
        if self.start is not None and self.t_start is not None and t is not None:
            stunden = (jetzt - self.start).total_seconds() / 3600
            anstieg = t - self.t_start
            if stunden >= 0.25 and anstieg >= 0.2:
                rate = anstieg / stunden
        self.start = None
        self.t_start = None
        self.unwirksam = False
        return rate

    def pruefen(
        self,
        jetzt: datetime,
        t: float | None,
        theorie_k_h: float | None,
        pruefdauer: timedelta,
        mindestanteil: float,
    ) -> bool:
        """Läuft der Heizstab lange genug, ohne dass die Temperatur nennenswert steigt?"""
        if self.start is None or self.t_start is None or t is None:
            return False
        dauer = jetzt - self.start
        if dauer < pruefdauer:
            return False
        stunden = dauer.total_seconds() / 3600
        anstieg = t - self.t_start
        erwartet = 0.1 if theorie_k_h is None else max(0.1, theorie_k_h * stunden * mindestanteil)
        self.unwirksam = anstieg < erwartet
        return self.unwirksam


# ----------------------------------------------------------------------
# Abkühlung


class Abkuehlphase:
    """Ruhephase (Heizstab und Kühlung aus): lernt, wie schnell das Wasser von selbst abkühlt.

    Ein Messfenster gilt, sobald es mindestens 0,2 K kälter wurde und eine Stunde vergangen ist;
    danach beginnt das nächste. Wird es wärmer (Licht, warmer Raum), beginnt das Fenster neu.
    """

    MIN_ABFALL = 0.2
    MIN_DAUER = timedelta(hours=1)
    MAX_DAUER = timedelta(hours=12)

    def __init__(self) -> None:
        """Keine Phase aktiv."""
        self.start: datetime | None = None
        self.t_start: float | None = None
        self.raum_start: float | None = None

    @property
    def aktiv(self) -> bool:
        """Läuft gerade ein Messfenster?"""
        return self.start is not None

    def beginnen(self, jetzt: datetime, t: float | None, raum: float | None) -> None:
        """Messfenster beginnen."""
        self.start, self.t_start, self.raum_start = jetzt, t, raum

    def beenden(self) -> None:
        """Heizstab oder Kühlung läuft wieder – Fenster verwerfen."""
        self.start = self.t_start = self.raum_start = None

    def messen(self, jetzt: datetime, t: float | None, raum: float | None) -> tuple[float, float | None] | None:
        """Neue Messung: Abkühlrate in K/h und – mit Raumtemperatur – der Kennwert k in 1/h."""
        if self.start is None or t is None:
            return None
        if self.t_start is None:
            self.t_start, self.raum_start = t, raum
            return None
        dauer = jetzt - self.start
        abfall = self.t_start - t
        if abfall < -0.1:
            self.beginnen(jetzt, t, raum)
            return None
        if abfall >= self.MIN_ABFALL - 1e-9 and dauer >= self.MIN_DAUER:
            rate = abfall / (dauer.total_seconds() / 3600)
            k: float | None = None
            raeume = [r for r in (self.raum_start, raum) if r is not None]
            if raeume:
                abstand = (self.t_start + t) / 2 - sum(raeume) / len(raeume)
                if abstand >= 0.5:
                    k = rate / abstand
            self.beginnen(jetzt, t, raum)
            return rate, k
        if dauer >= self.MAX_DAUER:
            self.beginnen(jetzt, t, raum)
        return None


class Kuehlphase:
    """Lüfter läuft: lernt die Kühlrate in K/h."""

    def __init__(self) -> None:
        """Keine Phase aktiv."""
        self.start: datetime | None = None
        self.t_start: float | None = None

    def beginnen(self, jetzt: datetime, t: float | None) -> None:
        """Kühlung wurde eingeschaltet."""
        self.start, self.t_start = jetzt, t

    def beenden(self, jetzt: datetime, t: float | None) -> float | None:
        """Kühlung aus: gemessene Rate, wenn die Phase aussagekräftig war."""
        rate: float | None = None
        if self.start is not None and self.t_start is not None and t is not None:
            stunden = (jetzt - self.start).total_seconds() / 3600
            abfall = self.t_start - t
            if stunden >= 0.25 and abfall >= 0.2:
                rate = abfall / stunden
        self.start = self.t_start = None
        return rate


def lernen(alt: float | None, neu: float, gewicht: float = 0.3) -> float:
    """Lernwert gleitend nachführen."""
    return round(neu if alt is None else (1 - gewicht) * alt + gewicht * neu, 4)


def stunden_bis_abgekuehlt(
    t: float | None, ziel: float, raum: float | None, k: float | None, rate: float | None
) -> float | None:
    """Stunden, bis das Wasser von selbst auf ``ziel`` abgekühlt ist.

    Mit Raumtemperatur und Kennwert k nach Newton (je näher am Raum, desto langsamer),
    sonst linear mit der gelernten Rate. ``None``, wenn es nie so weit abkühlt.
    """
    if t is None:
        return None
    if t <= ziel:
        return 0.0
    if raum is not None and k:
        if raum >= ziel:
            return None
        return math.log((t - raum) / (ziel - raum)) / k
    if rate and rate > 0:
        return (t - ziel) / rate
    return None
