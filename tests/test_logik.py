"""Reine Logik ohne Home Assistant."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

import conftest  # noqa: F401 – Attrappen laden

from custom_components.pebs_aquarium.energie import Differenz, Integrator, Zaehlwerk, periodenbeginn
from custom_components.pebs_aquarium.erreichbarkeit import (
    DiagnoseDaten,
    Erreichbarkeitswaechter,
    dauer_text,
    diagnose_saetze,
)
from custom_components.pebs_aquarium.hilfen import (
    energie_in_kwh,
    kurzname,
    leistung_in_w,
    preis_in_eur_kwh,
    volumen_in_ml,
)
from custom_components.pebs_aquarium.nachfuellen import (
    NfEingaenge,
    NfEinstellungen,
    NfEnde,
    NfSperre,
    NfZustand,
    Nachfuellautomatik,
)
from custom_components.pebs_aquarium.pflege import Tagesverlauf, faelligkeit_text, reichweite_tage
from custom_components.pebs_aquarium.temperatur import (
    Abkuehlphase,
    Eingabe,
    Grenzen,
    Grund,
    Heizphase,
    Lage,
    Messwert,
    Modus,
    Status,
    Temperaturfilter,
    Verwurf,
    aufheizdauer_min,
    entscheiden,
    grenzen_gueltig,
    kombinieren,
    stunden_bis_abgekuehlt,
    theoretische_rate,
)
from custom_components.pebs_aquarium.zeitplan import (
    PlanFehler,
    Tagesplan,
    co2_nach_ph,
    helligkeit,
    ist_werktag,
    plan_aus_zeiten,
    plan_lesen,
    plan_text,
    tagesplan,
    ueberblenden,
)
from ha_attrappe import ZEITZONE

T0 = datetime(2026, 11, 26, 12, 0, tzinfo=ZEITZONE)
G = Grenzen(24.0, 26.0, 0.3, 0.3)


def _lage(t: float | None) -> Lage:
    return Lage(t, t, t, "sensor_1" if t is not None else "keine")


def _filter() -> Temperaturfilter:
    return Temperaturfilter(10, 35, 1.5, timedelta(minutes=10), 0.5)


# ---------------------------------------------------------------- Plausibilität


def test_filter_verwirft_unmoegliche_werte() -> None:
    f = _filter()
    assert f.pruefen("25.0", T0, T0).wert == 25.0
    for roh in ("0", "45", "85.0", "-127"):
        m = f.pruefen(roh, T0 + timedelta(seconds=1), T0)
        assert m.wert is None and m.verwurf is Verwurf.AUSSERHALB and m.neu_verworfen
    m = f.pruefen("unavailable", T0, T0)
    assert m.wert is None and m.verwurf is Verwurf.NICHT_VERFUEGBAR


def test_filter_sprung_wird_erst_nach_bestaetigung_uebernommen() -> None:
    f = _filter()
    f.pruefen("25.0", T0, T0)
    m = f.pruefen("17.0", T0 + timedelta(minutes=1), T0 + timedelta(minutes=1))
    assert m.wert == 25.0 and m.verwurf is Verwurf.SPRUNG and m.neu_verworfen
    # Gleiche Messung erneut geprüft (Takt) bestätigt nicht
    m = f.pruefen("17.0", T0 + timedelta(minutes=1), T0 + timedelta(minutes=2))
    assert m.wert == 25.0 and not m.neu_verworfen
    # Zweiter, eigener Messwert in der Nähe bestätigt
    m = f.pruefen("17.2", T0 + timedelta(minutes=3), T0 + timedelta(minutes=3))
    assert m.wert == 17.2 and m.verwurf is None


def test_filter_ausreisser_wird_ignoriert() -> None:
    f = _filter()
    f.pruefen("25.0", T0, T0)
    assert f.pruefen("35.0", T0 + timedelta(minutes=1), T0).wert == 25.0
    m = f.pruefen("25.1", T0 + timedelta(minutes=2), T0 + timedelta(minutes=2))
    assert m.wert == 25.1 and f.kandidat is None


def test_filter_sprung_nach_zeit_bestaetigt() -> None:
    f = _filter()
    f.pruefen("25.0", T0, T0)
    messung = T0 + timedelta(minutes=1)
    f.pruefen("29.0", messung, messung)
    assert f.pruefen("29.0", messung, messung + timedelta(minutes=9)).wert == 25.0
    assert f.pruefen("29.0", messung, messung + timedelta(minutes=10)).wert == 29.0


def test_filter_raumtemperatur_und_veraltet() -> None:
    f = _filter()
    assert f.pruefen("34.0", T0, T0, raum=20.0, raum_abweichung=12).verwurf is Verwurf.RAUM
    assert f.pruefen("25.0", T0, T0, raum=20.0, raum_abweichung=12).wert == 25.0
    assert f.pruefen("25.0", T0, T0, veraltet=True).verwurf is Verwurf.VERALTET


def test_kombinieren() -> None:
    a, b = Messwert(25.0), Messwert(24.0)
    lage = kombinieren(a, b, 1.5)
    assert (lage.anzeige, lage.heizen, lage.kuehlen, lage.uneinig) == (25.0, 25.0, 24.0, False)
    assert kombinieren(Messwert(25.0), Messwert(22.0), 1.5).uneinig
    assert kombinieren(Messwert(None), b, 1.5).quelle == "sensor_2"
    assert kombinieren(Messwert(None), Messwert(None), 1.5).anzeige is None


# ---------------------------------------------------------------- Regelung


def test_grenzen_brauchen_totzone() -> None:
    assert grenzen_gueltig(G, 0.5)
    assert not grenzen_gueltig(Grenzen(24.0, 25.0, 0.3, 0.3), 0.5)
    assert grenzen_gueltig(Grenzen(24.0, 25.1, 0.3, 0.3), 0.5)


def test_automatik_heizen_mit_hysterese() -> None:
    e = entscheiden(Eingabe(_lage(23.9), G, heiz_an=False, kuehl_an=False))
    assert (e.heizen, e.kuehlen, e.status) == (True, False, Status.HEIZT)
    assert entscheiden(Eingabe(_lage(24.2), G, heiz_an=True)).heizen is True
    e = entscheiden(Eingabe(_lage(24.3), G, heiz_an=True))
    assert e.heizen is False and e.heiz_grund is Grund.ZIEL_ERREICHT
    assert entscheiden(Eingabe(_lage(24.1), G, heiz_an=False)).heizen is False


def test_automatik_kuehlen_mit_hysterese() -> None:
    assert entscheiden(Eingabe(_lage(26.1), G, kuehl_an=False)).kuehlen is True
    assert entscheiden(Eingabe(_lage(25.8), G, kuehl_an=True)).kuehlen is True
    assert entscheiden(Eingabe(_lage(25.7), G, kuehl_an=True)).kuehlen is False
    e = entscheiden(Eingabe(_lage(25.0), G))
    assert (e.heizen, e.kuehlen, e.status) == (False, False, Status.OK)


def test_wechselsperre_und_notfall() -> None:
    e = entscheiden(Eingabe(_lage(26.4), G, kuehl_wechselsperre=True))
    assert e.kuehlen is False and e.status is Status.WARTET
    assert entscheiden(Eingabe(_lage(27.1), G, kuehl_wechselsperre=True, notfall_abstand=1.0)).kuehlen is True
    assert entscheiden(Eingabe(_lage(23.5), G, heiz_wechselsperre=True)).heizen is False
    assert entscheiden(Eingabe(_lage(22.9), G, heiz_wechselsperre=True)).heizen is True


def test_handbetrieb_mit_sicherheitsgrenzen() -> None:
    assert entscheiden(Eingabe(_lage(25.0), G, heiz_modus=Modus.EIN)).heizen is True
    e = entscheiden(Eingabe(_lage(26.0), G, heiz_modus=Modus.EIN))
    assert e.heizen is False and e.heiz_grund is Grund.HOECHSTTEMPERATUR
    assert entscheiden(Eingabe(_lage(24.0), G, kuehl_modus=Modus.EIN)).kuehlen is False
    assert entscheiden(Eingabe(_lage(23.0), G, heiz_modus=Modus.AUS)).heizen is False


def test_nie_beide_gleichzeitig() -> None:
    e = entscheiden(Eingabe(_lage(25.0), G, heiz_modus=Modus.EIN, kuehl_modus=Modus.EIN))
    assert not (e.heizen and e.kuehlen)
    for t in (24.1, 24.5, 25.0, 25.5, 25.9):
        for heiz_an in (True, False):
            for kuehl_an in (True, False):
                e = entscheiden(Eingabe(_lage(t), G, heiz_an=heiz_an, kuehl_an=kuehl_an))
                assert not (e.heizen and e.kuehlen)


def test_ausfall_wartung_halten_leckage() -> None:
    e = entscheiden(Eingabe(_lage(None), G, ausfall=True))
    assert (e.heizen, e.kuehlen, e.status) == (False, False, Status.SENSORSTOERUNG)
    e = entscheiden(Eingabe(_lage(None), G, halten=True))
    assert (e.heizen, e.kuehlen, e.status) == (None, None, Status.PRUEFUNG)
    e = entscheiden(Eingabe(_lage(23.0), G, wartung=True))
    assert (e.heizen, e.kuehlen, e.status) == (False, False, Status.WARTUNG)
    e = entscheiden(Eingabe(_lage(23.0), G, leckage=True, heiz_gesperrt=True))
    assert e.heizen is False and e.status is Status.LECKAGE
    e = entscheiden(Eingabe(_lage(23.0), G, heiz_vorhanden=False))
    assert e.heizen is None and e.status is Status.ZU_KALT


def test_heizphase_lernen_und_wirkung() -> None:
    phase = Heizphase()
    phase.beginnen(T0, 23.5)
    assert phase.beenden(T0 + timedelta(minutes=30), 24.0) == 1.0
    phase.beginnen(T0, 23.5)
    assert not phase.pruefen(T0 + timedelta(minutes=59), 23.5, 0.86, timedelta(minutes=60), 0.25)
    assert phase.pruefen(T0 + timedelta(minutes=60), 23.55, 0.86, timedelta(minutes=60), 0.25)
    phase.beginnen(T0, 23.5)
    assert not phase.pruefen(T0 + timedelta(minutes=60), 23.9, 0.86, timedelta(minutes=60), 0.25)
    assert round(theoretische_rate(100, 100), 3) == 0.86
    assert theoretische_rate(0, 100) is None
    assert round(aufheizdauer_min(23.5, 24.3, 0.8), 6) == 60.0
    assert aufheizdauer_min(24.5, 24.3, None) == 0.0


# ---------------------------------------------------------------- Energie


def test_zaehlwerk_perioden_und_kosten() -> None:
    z = Zaehlwerk()
    z.buchen(0.5, 0.30, T0)
    z.buchen(0.25, 0.40, T0 + timedelta(minutes=30))
    assert round(z.kwh, 3) == 0.75 and round(z.eur, 3) == 0.25
    assert round(z.periode("stunde").kwh, 3) == 0.75
    z.buchen(0.1, 0.30, T0 + timedelta(hours=1))
    assert round(z.periode("stunde").kwh, 3) == 0.1 and round(z.periode("stunde").vor_kwh, 3) == 0.75
    assert round(z.periode("tag").kwh, 3) == 0.85
    z.weiterschalten(datetime(2026, 12, 1, 0, 5, tzinfo=ZEITZONE))
    assert z.periode("tag").kwh == 0 and z.periode("monat").kwh == 0 and round(z.periode("jahr").kwh, 3) == 0.85
    assert round(z.periode("monat").vor_kwh, 3) == 0.85
    neu = Zaehlwerk.aus_dict(z.als_dict())
    assert neu.als_dict() == z.als_dict()
    assert periodenbeginn("monat", T0) == datetime(2026, 11, 1, tzinfo=ZEITZONE)


def test_differenz_ruecksetzung_und_zittern() -> None:
    d = Differenz(max_sprung=10)
    assert d.neuer_wert(100.0) == 0
    assert d.neuer_wert(100.5) == 0.5
    assert d.neuer_wert(100.45) == 0  # Zittern
    assert d.neuer_wert(100.6) == 0.1 or round(d.letzter, 2) == 100.6
    assert d.neuer_wert(0.2) == 0.2  # Zähler zurückgesetzt
    assert d.neuer_wert(500.0) == 0  # unplausibler Sprung
    assert d.neuer_wert(None) == 0


def test_integrator() -> None:
    i = Integrator()
    i.setzen(100, T0)
    assert round(i.setzen(0, T0 + timedelta(minutes=12)), 6) == 0.02
    assert i.fortschreiben(T0 + timedelta(hours=1)) == 0
    i.setzen(100, T0 + timedelta(hours=1))
    # Längere Lücken werden begrenzt (z. B. Home Assistant hing)
    assert round(i.fortschreiben(T0 + timedelta(hours=3)), 6) == 0.025


def test_einheiten() -> None:
    assert energie_in_kwh("1500", "Wh") == 1.5
    assert leistung_in_w("0.116", "kW") == 116.0
    assert volumen_in_ml("0.5", "L") == 500
    assert preis_in_eur_kwh("37.25", "ct/kWh") == 0.3725
    assert preis_in_eur_kwh("0.3725", "€/kWh") == 0.3725
    assert preis_in_eur_kwh("38", None) == 0.38
    assert preis_in_eur_kwh("unknown", None) is None
    assert kurzname("Aquarium Wohnzimmer") == "aquarium_wohnzimmer"
    assert kurzname("Kühlbecken") == "kuehlbecken"


# ---------------------------------------------------------------- Pflege


def test_faelligkeit_als_text() -> None:
    heute = date(2026, 11, 26)
    f = lambda tage: faelligkeit_text(heute + timedelta(days=tage), heute)  # noqa: E731
    assert f(0) == "heute"
    assert f(1) == "morgen"
    assert f(3) == "in 3 Tagen"
    assert f(7) == "in 1 Woche"
    assert f(17) == "in 2 Wochen und 3 Tagen"
    assert faelligkeit_text(date(2027, 1, 9), heute) == "in 1 Monat und 2 Wochen"
    assert faelligkeit_text(date(2026, 12, 28), heute) == "in 1 Monat und 2 Tagen"
    assert f(-1) == "seit gestern überfällig"
    assert f(-4) == "seit 4 Tagen überfällig"
    assert faelligkeit_text(heute + timedelta(days=17), heute, "en") == "in 2 weeks and 3 days"
    assert faelligkeit_text(None, heute) is None


def test_tagesverlauf_und_reichweite() -> None:
    v = Tagesverlauf()
    heute = date(2026, 11, 26)
    for tage_zurueck in range(1, 8):
        v.buchen(2.0, heute - timedelta(days=tage_zurueck))
    v.buchen(5.0, heute)
    assert v.heute(heute) == 5.0
    assert v.mittel_pro_tag(heute) == 2.0
    assert reichweite_tage(100, 2.0) == 50
    assert Tagesverlauf().mittel_pro_tag(heute) is None
    neu = Tagesverlauf()
    neu.buchen(3.0, heute - timedelta(days=1))
    assert neu.mittel_pro_tag(heute) == 3.0


# ---------------------------------------------------------------- Nachfüllen


def _nf(**einst: object) -> Nachfuellautomatik:
    standard = {
        "max_laufzeit": timedelta(seconds=60),
        "verzoegerung": timedelta(seconds=30),
        "pause": timedelta(minutes=60),
        "max_laeufe_tag": 6,
        "foerdermenge_l_h": 36.0,
    }
    standard.update(einst)
    return Nachfuellautomatik(NfEinstellungen(**standard))  # type: ignore[arg-type]


def test_nachfuellen_normaler_lauf() -> None:
    nf = _nf()
    heute = T0.date()
    a = nf.pruefen(T0, heute, NfEingaenge(freigabe=True, niedrig=True))
    assert a.pumpe is None and nf.zustand is NfZustand.WARTET and a.naechste_pruefung == T0 + timedelta(seconds=30)
    a = nf.pruefen(T0 + timedelta(seconds=30), heute, NfEingaenge(freigabe=True, niedrig=True))
    assert a.pumpe is True and a.gestartet
    a = nf.pruefen(T0 + timedelta(seconds=50), heute, NfEingaenge(freigabe=True, niedrig=False))
    assert a.pumpe is False and a.beendet is NfEnde.VOLL and round(a.liter, 3) == 0.2
    assert nf.laeufe_heute == 1 and round(nf.liter_heute, 3) == 0.2
    # Pause bis zur nächsten Nachfüllung
    a = nf.pruefen(T0 + timedelta(minutes=5), heute, NfEingaenge(freigabe=True, niedrig=True))
    assert a.pumpe is None and nf.zustand is NfZustand.WARTET


def test_nachfuellen_hoechstlaufzeit_sperrt() -> None:
    nf = _nf(verzoegerung=timedelta(0))
    heute = T0.date()
    assert nf.pruefen(T0, heute, NfEingaenge(freigabe=True, niedrig=True)).gestartet
    a = nf.pruefen(T0 + timedelta(seconds=60), heute, NfEingaenge(freigabe=True, niedrig=True))
    assert a.pumpe is False and a.gesperrt is NfSperre.LAUFZEIT and nf.zustand is NfZustand.GESPERRT
    assert nf.pruefen(T0 + timedelta(hours=3), heute, NfEingaenge(freigabe=True, niedrig=True)).pumpe is False
    nf.entsperren()
    assert nf.zustand is NfZustand.BEREIT


def test_nachfuellen_ueberlaufschutz_und_widerspruch() -> None:
    nf = _nf(verzoegerung=timedelta(0))
    heute = T0.date()
    nf.pruefen(T0, heute, NfEingaenge(freigabe=True, niedrig=True, hoch=False))
    a = nf.pruefen(T0 + timedelta(seconds=10), heute, NfEingaenge(freigabe=True, niedrig=False, hoch=True))
    assert a.beendet is NfEnde.UEBERLAUFSCHUTZ and a.gesperrt is None
    nf2 = _nf(verzoegerung=timedelta(0))
    a = nf2.pruefen(T0, heute, NfEingaenge(freigabe=True, niedrig=True, hoch=True))
    assert a.gesperrt is NfSperre.WIDERSPRUCH


def test_nachfuellen_tagesgrenze_leckage_wartung() -> None:
    nf = _nf(verzoegerung=timedelta(0), pause=timedelta(0), max_laeufe_tag=2)
    heute = T0.date()
    t = T0
    for _ in range(2):
        assert nf.pruefen(t, heute, NfEingaenge(freigabe=True, niedrig=True)).gestartet
        t += timedelta(seconds=10)
        nf.pruefen(t, heute, NfEingaenge(freigabe=True, niedrig=False))
        t += timedelta(seconds=10)
    assert nf.pruefen(t, heute, NfEingaenge(freigabe=True, niedrig=True)).gesperrt is NfSperre.TAGESMENGE
    nf.entsperren()
    nf.pruefen(t, heute + timedelta(days=1), NfEingaenge(freigabe=True, niedrig=False))
    assert nf.laeufe_heute == 0
    nf3 = _nf(verzoegerung=timedelta(0))
    nf3.pruefen(T0, heute, NfEingaenge(freigabe=True, niedrig=True))
    a = nf3.pruefen(T0 + timedelta(seconds=5), heute, NfEingaenge(freigabe=True, niedrig=True, leckage=True))
    assert a.pumpe is False and a.gesperrt is NfSperre.LECKAGE
    nf4 = _nf(verzoegerung=timedelta(0))
    assert nf4.pruefen(T0, heute, NfEingaenge(freigabe=True, niedrig=True, unterbrechen=True)).pumpe is False
    assert nf4.zustand is NfZustand.PAUSE


def test_nachfuellen_von_hand_und_speichern() -> None:
    nf = _nf()
    heute = T0.date()
    nf.hand_starten()
    a = nf.pruefen(T0, heute, NfEingaenge(freigabe=False, niedrig=True))
    assert a.gestartet
    assert nf.pruefen(T0 + timedelta(seconds=5), heute, NfEingaenge(freigabe=False, niedrig=True)).pumpe is True
    nf.sperren(NfSperre.LAUFZEIT)
    neu = _nf()
    neu.laden(nf.als_dict())
    assert neu.sperre is NfSperre.LAUFZEIT and neu.zustand is NfZustand.GESPERRT


# ---------------------------------------------------------------- Zeitplan


def _plan(text: str, tag: date = date(2026, 11, 26), werktag: bool = True) -> Tagesplan:
    return tagesplan(tag, ZEITZONE, werktag, plan_lesen(text))


def test_plan_lesen_beliebig_viele_zeiten() -> None:
    assert plan_lesen("6:00-13:00, 15.00 bis 23:30") == [("06:00", "13:00"), ("15:00", "23:30")]
    assert plan_lesen("08:00–10:00; 11:00–12:00\n14:00–24:00") == [("08:00", "10:00"), ("11:00", "12:00"), ("14:00", "24:00")]
    assert plan_lesen("sa-13:00, 15:00-SU") == [("SA", "13:00"), ("15:00", "SU")]
    assert plan_lesen("") == [] and plan_lesen("aus") == []
    for falsch in ("13:00-06:00", "25:00-26:00", "morgens", "10:00"):
        try:
            plan_lesen(falsch)
        except PlanFehler:
            continue
        raise AssertionError(falsch)
    assert plan_text(plan_lesen("6:00-13:00,15:00-23:30")) == "06:00–13:00, 15:00–23:30"
    assert plan_aus_zeiten("06:00:00", "22:00:00", "12:00:00", "15:00:00") == "06:00–12:00, 15:00–22:00"
    assert plan_aus_zeiten("11:00:00", "20:00:00", "13:00:00", "13:00:00") == "11:00–20:00"


def test_lichtplan_mit_rampen() -> None:
    f = _plan("11:00–20:00")
    rampe = timedelta(minutes=30)
    zu = lambda h, m=0: datetime(2026, 11, 26, h, m, tzinfo=ZEITZONE)  # noqa: E731
    assert helligkeit(zu(10, 59), f, 80, rampe, rampe) == 0
    assert helligkeit(zu(11), f, 80, rampe, rampe) == 1.0
    assert helligkeit(zu(11, 15), f, 80, rampe, rampe) == 40.0
    assert helligkeit(zu(14), f, 80, rampe, rampe) == 80.0
    assert helligkeit(zu(19, 45), f, 80, rampe, rampe) == 40.0
    assert helligkeit(zu(20), f, 80, rampe, rampe) == 0
    assert f.dauer == timedelta(hours=9)
    assert ist_werktag(date(2026, 11, 28), True) and not ist_werktag(date(2026, 11, 28))
    assert not Tagesplan().enthaelt(zu(12))


def test_mehrere_zyklen_immer_gedimmt() -> None:
    f = _plan("06:00–13:00, 15:00–17:00, 18:00–23:30")
    zu = lambda h, m=0: datetime(2026, 11, 26, h, m, tzinfo=ZEITZONE)  # noqa: E731
    auf, ab, zwischen = timedelta(minutes=60), timedelta(minutes=30), timedelta(minutes=10)
    assert helligkeit(zu(6, 30), f, 100, auf, ab, zwischen) == 50.0  # Sonnenaufgang 60 min
    assert helligkeit(zu(12, 55), f, 100, auf, ab, zwischen) == 50.0  # Pause: 10 min herunter
    assert helligkeit(zu(14), f, 100, auf, ab, zwischen) == 0
    assert helligkeit(zu(15, 5), f, 100, auf, ab, zwischen) == 50.0  # 10 min hoch
    assert helligkeit(zu(16, 55), f, 100, auf, ab, zwischen) == 50.0
    assert helligkeit(zu(23, 15), f, 100, auf, ab, zwischen) == 50.0  # Sonnenuntergang 30 min
    assert f.dauer == timedelta(hours=14, minutes=30)
    # CO2 45 min vor jedem Licht an, 60 min vor jedem Licht aus
    co2 = f.verschoben(-timedelta(minutes=45), -timedelta(minutes=60))
    assert [(f"{v:%H:%M}", f"{b:%H:%M}") for v, b in co2.abschnitte()] == [
        ("05:15", "12:00"), ("14:15", "16:00"), ("17:15", "22:30"),
    ]
    # Sanftes Überblenden (Handbetrieb)
    assert ueberblenden(0, 80, zu(12), zu(12, 5), timedelta(minutes=10)) == 40.0
    assert ueberblenden(0, 80, zu(12), zu(12, 30), timedelta(minutes=10)) == 80


def test_co2_nach_ph() -> None:
    assert co2_nach_ph(7.0, 6.8, 0.1, False) is True
    assert co2_nach_ph(6.75, 6.8, 0.1, True) is True
    assert co2_nach_ph(6.69, 6.8, 0.1, True) is False
    assert co2_nach_ph(6.75, 6.8, 0.1, False) is False
    assert co2_nach_ph(None, 6.8, 0.1, False) is None


# ---------------------------------------------------------------- Erreichbarkeit


def test_erreichbarkeit_zaehlen_und_melden() -> None:
    w = Erreichbarkeitswaechter(timedelta(seconds=30), timedelta(minutes=5))
    heute = "2026-11-26"
    assert not w.pruefen("switch.x", False, T0, T0 + timedelta(seconds=10), heute).beginn
    erg = w.pruefen("switch.x", False, T0, T0 + timedelta(seconds=40), heute)
    assert erg.beginn and not erg.melden
    assert w.pruefen("switch.x", False, T0, T0 + timedelta(minutes=5), heute).melden
    assert not w.pruefen("switch.x", False, T0, T0 + timedelta(minutes=6), heute).melden
    erg = w.pruefen("switch.x", True, None, T0 + timedelta(minutes=8), heute)
    assert erg.ende and erg.war_gemeldet and erg.dauer_s == 480
    summe = w.summe(T0 + timedelta(minutes=9), heute)
    assert summe["heute"] == 1 and summe["heute_s"] == 480 and summe["letzter"] == "switch.x"
    # Kurzer Aussetzer zählt nicht
    w.pruefen("switch.x", False, T0 + timedelta(minutes=10), T0 + timedelta(minutes=10), heute)
    assert not w.pruefen("switch.x", True, None, T0 + timedelta(minutes=10, seconds=20), heute).ende
    assert w.summe(T0, "2026-11-27")["heute"] == 0


def test_diagnose() -> None:
    d = DiagnoseDaten(geraet="S26", geraet_entitaeten=5, geraet_nicht_verfuegbar=5, signal="-88 dBm")
    text = " ".join(diagnose_saetze(d))
    assert "komplett offline" in text and "-88 dBm" in text
    d = DiagnoseDaten(integration="Tuya", integration_zustand="setup_retry", integration_grund="Cloud")
    assert "nicht geladen" in diagnose_saetze(d)[0]
    d = DiagnoseDaten(verbindung_aus=True, verbindung_fehler="kein Bluetooth-Proxy sieht das Gerät")
    assert "Bluetooth-Proxy" in diagnose_saetze(d)[0]
    d = DiagnoseDaten(integration="Tuya", integration_entitaeten=20, integration_nicht_verfuegbar=19, geraet_entitaeten=2, geraet_nicht_verfuegbar=2)
    assert "Ganze Integration" in diagnose_saetze(d)[0]
    assert diagnose_saetze(DiagnoseDaten(fehlt=True))[0].startswith("Entität existiert nicht")
    assert diagnose_saetze(DiagnoseDaten()) == ["Keine Ursache erkennbar."]
    assert dauer_text(45) == "45 s" and dauer_text(600) == "10 min" and dauer_text(7500) == "2 h 5 min"


def test_abkuehlphase_misst_rate_und_kennwert() -> None:
    start = datetime(2026, 11, 26, 23, 0, tzinfo=ZEITZONE)
    phase = Abkuehlphase()
    phase.beginnen(start, 24.3, 22.0)
    assert phase.messen(start + timedelta(minutes=40), 24.0, 22.0) is None  # noch keine Stunde
    rate, k = phase.messen(start + timedelta(hours=2), 24.0, 22.0)  # type: ignore[misc]
    assert rate == pytest.approx(0.15) and k == pytest.approx(0.15 / 2.15)
    # Neues Fenster ab hier; wird es wärmer, beginnt es neu
    assert phase.messen(start + timedelta(hours=3), 24.2, 22.0) is None
    assert phase.t_start == 24.2


def test_zeit_bis_mindesttemperatur() -> None:
    # Newton: 24 °C, Raum 22 °C, Ziel 23 °C, k = 0,1/h → ln(2/1)/0,1 ≈ 6,9 h
    assert stunden_bis_abgekuehlt(24.0, 23.0, 22.0, 0.1, None) == pytest.approx(6.93, abs=0.01)
    assert stunden_bis_abgekuehlt(24.0, 23.0, 23.5, 0.1, None) is None  # Raum wärmer als Ziel
    assert stunden_bis_abgekuehlt(24.0, 23.0, None, None, 0.25) == pytest.approx(4.0)
    assert stunden_bis_abgekuehlt(22.9, 23.0, 22.0, 0.1, None) == 0.0
