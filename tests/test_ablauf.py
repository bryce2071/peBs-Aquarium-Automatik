"""Abläufe mit nachgebautem Home Assistant."""

from __future__ import annotations

from datetime import date
import logging

import pytest

from conftest import (
    CO2,
    DUENGER_2_MENGE,
    DUENGER_MENGE,
    DUENGER_REST,
    GRUND_OPTIONEN,
    HEIZ,
    HEIZ_ZAEHLER,
    KUEHL,
    KUEHL_LEISTUNG,
    LAMPE,
    LECK,
    LICHT,
    NF_HOCH,
    NF_PUMPE,
    NF_SENSOR,
    PH,
    PREIS,
    PUMPE,
    RAUM,
    STOERUNG,
    STUFE,
    TEMP,
    TEMP_2,
    aquarium,
    einrichten,
    entitaet,
    laufen_lassen,
    logbuch,
    meldungen,
    ortszeit,
    setzen,
    warten,
    zustand,
)
import ha_attrappe

# ---------------------------------------------------------------- Regelung


async def test_heizen_und_kuehlen_kommen_sich_nicht_in_die_quere() -> None:
    hass = aquarium(23.8)
    await einrichten(hass)
    assert hass.states.get(HEIZ).state == "on"
    assert zustand(hass, "sensor.aquarium_status") == "heizt"
    await setzen(hass, TEMP, 24.1)
    assert hass.states.get(HEIZ).state == "on"  # Hysterese
    await setzen(hass, TEMP, 24.3)
    assert hass.states.get(HEIZ).state == "off"
    # Überschwingen bis über die Höchsttemperatur: Kühlung wartet die Wechselsperre ab
    await setzen(hass, TEMP, 25.5)
    await setzen(hass, TEMP, 26.4)
    assert hass.states.get(KUEHL).state == "off"
    assert zustand(hass, "sensor.aquarium_status") == "wartet"
    await warten(hass, minutes=15)
    assert hass.states.get(KUEHL).state == "on"
    assert hass.states.get(HEIZ).state == "off"
    await setzen(hass, TEMP, 25.7)
    assert hass.states.get(KUEHL).state == "off"
    assert zustand(hass, "sensor.aquarium_status") == "ok"


async def test_sensorausfall_schaltet_alles_aus_mit_logeintrag(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    hass = aquarium(23.5)
    await einrichten(hass)
    assert hass.states.get(HEIZ).state == "on"
    await setzen(hass, TEMP, "unavailable")
    await warten(hass, minutes=2)
    assert hass.states.get(HEIZ).state == "on"  # noch in der Frist
    assert zustand(hass, "sensor.aquarium_status") == "pruefung"
    await warten(hass, minutes=1)
    assert hass.states.get(HEIZ).state == "off"
    assert hass.states.get(KUEHL).state == "off"
    assert zustand(hass, "binary_sensor.aquarium_sensorstoerung") is True
    assert zustand(hass, "sensor.aquarium_status") == "sensorstoerung"
    assert any("Heizstab und Kühlung wurden ausgeschaltet" in m for m in meldungen(hass))
    assert any("Heizstab und Kühlung wurden ausgeschaltet" in m for m in logbuch(hass))
    assert any("Heizstab und Kühlung wurden ausgeschaltet" in r.message for r in caplog.records)
    # Sensor kommt zurück
    await setzen(hass, TEMP, 23.6)
    assert zustand(hass, "binary_sensor.aquarium_sensorstoerung") is False
    assert hass.states.get(HEIZ).state == "on"
    assert any("wieder gültig" in m for m in meldungen(hass))


async def test_unplausible_werte_werden_verworfen() -> None:
    hass = aquarium(25.0)
    await einrichten(hass)
    await setzen(hass, TEMP, 17.0)  # Sprung
    assert hass.states.get(HEIZ).state == "off"
    assert zustand(hass, "sensor.aquarium_wassertemperatur") == 25.0
    assert hass.services.gefiltert("homeassistant", "update_entity")[-1]["entity_id"] == [TEMP]
    assert any("verworfen" in m for m in logbuch(hass))
    await setzen(hass, TEMP, 25.1)  # Ausreißer war einmalig
    assert zustand(hass, "sensor.aquarium_wassertemperatur") == 25.1
    # Echter Temperatursturz: zweiter Messwert bestätigt
    await setzen(hass, TEMP, 21.0)
    assert hass.states.get(HEIZ).state == "off"
    await setzen(hass, TEMP, 21.1)
    assert zustand(hass, "sensor.aquarium_wassertemperatur") == 21.1
    assert hass.states.get(HEIZ).state == "on"


async def test_unmoeglicher_wert_fuehrt_zum_ausfall() -> None:
    hass = aquarium(23.5)
    await einrichten(hass)
    await setzen(hass, TEMP, 45.0)
    assert zustand(hass, "sensor.aquarium_wassertemperatur") is None
    await warten(hass, minutes=3)
    assert hass.states.get(HEIZ).state == "off"
    assert "außerhalb" in entitaet(hass, "binary_sensor.aquarium_sensorstoerung").extra_state_attributes["grund"]


async def test_sprung_nach_zehn_minuten_bestaetigt() -> None:
    hass = aquarium(25.0)
    await einrichten(hass)
    await setzen(hass, TEMP, 22.0)
    await warten(hass, minutes=9)
    assert zustand(hass, "sensor.aquarium_wassertemperatur") == 25.0
    await warten(hass, minutes=2)
    assert zustand(hass, "sensor.aquarium_wassertemperatur") == 22.0
    assert hass.states.get(HEIZ).state == "on"


async def test_zweiter_sensor_als_ersatz_und_gegenprobe() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "temperatur_2": TEMP_2})
    await setzen(hass, TEMP, "unavailable")
    await warten(hass, minutes=5)
    assert zustand(hass, "binary_sensor.aquarium_sensorstoerung") is False
    assert entitaet(hass, "sensor.aquarium_wassertemperatur").extra_state_attributes["quelle"] == "sensor_2"
    await setzen(hass, TEMP, 23.4)
    await setzen(hass, TEMP_2, 25.0)
    await warten(hass, minutes=11)  # Sprung 25 → 23,4 bestätigen
    assert zustand(hass, "binary_sensor.aquarium_sensoren_uneinig") is True
    assert any("weichen" in m for m in meldungen(hass))
    # Geheizt wird nur, wenn beide zu kalt melden
    assert hass.states.get(HEIZ).state == "off"


async def test_raumtemperatur_als_plausibilitaet() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "raumtemperatur": RAUM, "raum_abweichung": 8.0})
    await setzen(hass, TEMP, 33.0)
    await setzen(hass, TEMP, 33.1)
    assert zustand(hass, "sensor.aquarium_wassertemperatur") is None


async def test_handbetrieb_und_kein_doppeltes_ein() -> None:
    hass = aquarium(25.0)
    await einrichten(hass)
    await entitaet(hass, "select.aquarium_heizstab_modus").async_select_option("ein")
    await laufen_lassen()
    assert hass.states.get(HEIZ).state == "on"
    await entitaet(hass, "select.aquarium_kuehlung_modus").async_select_option("ein")
    await laufen_lassen()
    assert zustand(hass, "select.aquarium_heizstab_modus") == "automatik"
    assert hass.states.get(HEIZ).state == "off"
    assert hass.states.get(KUEHL).state == "on"
    await entitaet(hass, "select.aquarium_kuehlung_modus").async_select_option("aus")
    await laufen_lassen()
    assert hass.states.get(KUEHL).state == "off"


async def test_grenzen_mit_zu_wenig_abstand_werden_abgelehnt() -> None:
    hass = aquarium(25.0)
    await einrichten(hass)
    with pytest.raises(ha_attrappe.ServiceValidationError) as fehler:
        await entitaet(hass, "number.aquarium_mindesttemperatur").async_set_native_value(25.5)
    assert fehler.value.translation_key == "abstand_zu_klein"
    await entitaet(hass, "number.aquarium_hoechsttemperatur").async_set_native_value(27.0)
    await entitaet(hass, "number.aquarium_mindesttemperatur").async_set_native_value(25.5)
    await laufen_lassen()
    assert hass.states.get(HEIZ).state == "on"


async def test_wartung() -> None:
    hass = aquarium(23.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "filterpumpe": PUMPE, "wartung_pumpe_aus": True})
    assert hass.states.get(HEIZ).state == "on"
    await entitaet(hass, "switch.aquarium_wartung").async_turn_on()
    await laufen_lassen()
    assert hass.states.get(HEIZ).state == "off"
    assert hass.states.get(PUMPE).state == "off"
    assert zustand(hass, "sensor.aquarium_status") == "wartung"
    await setzen(hass, TEMP, 21.0)
    await setzen(hass, TEMP, 21.1)
    assert zustand(hass, "binary_sensor.aquarium_temperaturalarm") is False  # kein Alarm während Wartung
    await warten(hass, minutes=61)
    assert hass.states.get(HEIZ).state == "on"
    assert hass.states.get(PUMPE).state == "on"
    assert zustand(hass, "binary_sensor.aquarium_temperaturalarm") is True


async def test_heizstab_wirkt_nicht() -> None:
    hass = aquarium(23.5)
    await einrichten(hass, {**GRUND_OPTIONEN, "liter": 100, "heizstab_watt": 100})
    await warten(hass, minutes=61)
    assert zustand(hass, "binary_sensor.aquarium_heizung_unwirksam") is True
    assert any("Heizstab wirkt nicht" in m for m in meldungen(hass))


async def test_aufheizprognose_und_lernen() -> None:
    hass = aquarium(23.5)
    await einrichten(hass, {**GRUND_OPTIONEN, "liter": 100, "heizstab_watt": 100})
    prognose = zustand(hass, "sensor.aquarium_aufheizprognose")
    assert prognose is not None
    minuten = (prognose - ha_attrappe.UHR.utcnow()).total_seconds() / 60
    assert 60 < minuten < 75  # 0,8 K bei ~0,69 K/h
    for wert in (23.6, 23.8, 24.0, 24.3):
        await warten(hass, minutes=10)
        await setzen(hass, TEMP, wert)
    assert hass.states.get(HEIZ).state == "off"
    assert zustand(hass, "sensor.aquarium_aufheizrate") == pytest.approx(1.2, abs=0.05)  # 0,8 K in 40 min


# ---------------------------------------------------------------- Energie


async def test_energie_aus_zaehler_leistung_und_schaetzung() -> None:
    hass = aquarium(25.0)
    optionen = {
        **GRUND_OPTIONEN,
        "heizstab_zaehler": HEIZ_ZAEHLER,
        "kuehlung_zaehler": KUEHL_LEISTUNG,
        "beleuchtung": LICHT,
        "beleuchtung_watt": 30,
        "strompreis_entitaet": PREIS,
    }
    await einrichten(hass, optionen)
    await setzen(hass, HEIZ_ZAEHLER, 10.5)
    assert zustand(hass, "sensor.aquarium_heizstab_energie_tag") == 0.5
    assert zustand(hass, "sensor.aquarium_heizstab_kosten_tag") == pytest.approx(0.5 * 0.3725, abs=1e-4)
    await setzen(hass, KUEHL_LEISTUNG, 20.0)
    await setzen(hass, LICHT, "on")
    await warten(hass, minutes=60)
    assert zustand(hass, "sensor.aquarium_kuehlung_energie_stunde") == pytest.approx(0.0, abs=5e-4)  # neue Stunde (letzte Minute zählt schon dazu)
    assert zustand(hass, "sensor.aquarium_kuehlung_energie_tag") == pytest.approx(0.02, abs=1e-4)
    assert zustand(hass, "sensor.aquarium_beleuchtung_energie_tag") == pytest.approx(0.03, abs=1e-4)
    assert zustand(hass, "sensor.aquarium_beleuchtung_laufzeit_tag") == pytest.approx(1.0, abs=0.02)
    assert zustand(hass, "sensor.aquarium_gesamt_energie_tag") == pytest.approx(0.55, abs=1e-3)
    assert zustand(hass, "sensor.aquarium_gesamt_leistung") == pytest.approx(50.0)
    assert entitaet(hass, "sensor.aquarium_strompreis_aktuell").extra_state_attributes["quelle"] == PREIS
    # Tageswechsel
    ha_attrappe.UHR.stellen(ortszeit(27, 0, 0, 30))
    hass.minute()
    await laufen_lassen()
    assert zustand(hass, "sensor.aquarium_heizstab_energie_tag") == 0
    assert entitaet(hass, "sensor.aquarium_heizstab_energie_tag").extra_state_attributes["vorperiode"] == 0.5
    assert zustand(hass, "sensor.aquarium_heizstab_energie_monat") == 0.5
    assert zustand(hass, "sensor.aquarium_heizstab_energie") == 0.5


async def test_gesamtzaehler_zaehlt_echte_messung_statt_summe() -> None:
    gesamt = "sensor.aqua_gesamt_energie"
    hass = aquarium(25.0)
    hass.states.setzen(gesamt, 100.0, {"device_class": "energy", "unit_of_measurement": "kWh"})
    optionen = {**GRUND_OPTIONEN, "heizstab_zaehler": HEIZ_ZAEHLER, "gesamt_zaehler": gesamt, "strompreis_entitaet": PREIS}
    entry = await einrichten(hass, optionen)
    await setzen(hass, HEIZ_ZAEHLER, 10.5)
    await setzen(hass, gesamt, 102.0)
    assert zustand(hass, "sensor.aquarium_heizstab_energie_tag") == 0.5
    assert zustand(hass, "sensor.aquarium_gesamt_energie_tag") == 2.0  # nicht 2,5
    assert zustand(hass, "sensor.aquarium_gesamt_kosten_tag") == pytest.approx(2.0 * 0.3725, abs=1e-4)
    assert entitaet(hass, "sensor.aquarium_gesamt_leistung").extra_state_attributes["erfassung"] == "zaehler"
    namen = [g["name"] for g in entitaet(hass, "sensor.aquarium_ausfaelle_heute").extra_state_attributes["geraete"]]
    assert "Stromzähler ganzes Aquarium" in namen
    # Neustart: Verbrauch dazwischen zählt mit
    from custom_components import pebs_aquarium

    assert await pebs_aquarium.async_unload_entry(hass, entry)
    gespeichert = ha_attrappe.Store.daten["pebs_aquarium.eintrag1"]
    hass2 = aquarium(25.0)
    hass2.states.setzen(gesamt, 103.0, {"device_class": "energy", "unit_of_measurement": "kWh"})
    await einrichten(hass2, optionen, gespeichert)
    assert zustand(hass2, "sensor.aquarium_gesamt_energie") == 3.0


async def test_gesamtzaehler_als_leistung() -> None:
    gesamt = "sensor.aqua_gesamt_leistung"
    hass = aquarium(25.0)
    hass.states.setzen(gesamt, 120.0, {"device_class": "power", "unit_of_measurement": "W"})
    await einrichten(hass, {**GRUND_OPTIONEN, "beleuchtung": LICHT, "beleuchtung_watt": 30, "gesamt_zaehler": gesamt})
    await setzen(hass, LICHT, "on")
    await warten(hass, minutes=30)
    assert zustand(hass, "sensor.aquarium_gesamt_leistung") == 120.0
    assert zustand(hass, "sensor.aquarium_gesamt_energie_tag") == pytest.approx(0.06, abs=1e-3)
    assert zustand(hass, "sensor.aquarium_beleuchtung_energie_tag") == pytest.approx(0.015, abs=1e-3)


async def test_fester_strompreis_aus_zahl() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "heizstab_zaehler": HEIZ_ZAEHLER})
    await entitaet(hass, "number.aquarium_strompreis").async_set_native_value(0.40)
    await setzen(hass, HEIZ_ZAEHLER, 11.0)
    assert zustand(hass, "sensor.aquarium_heizstab_kosten_tag") == pytest.approx(0.40)


# ---------------------------------------------------------------- Pumpe und Filter


async def test_futterpause_und_pumpenwarnung() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "filterpumpe": PUMPE, "filterpumpe_stoerungen": [STOERUNG]})
    await entitaet(hass, "switch.aquarium_futterpause").async_turn_on()
    await laufen_lassen()
    assert hass.states.get(PUMPE).state == "off"
    await warten(hass, minutes=11)
    assert hass.states.get(PUMPE).state == "on"
    assert zustand(hass, "switch.aquarium_futterpause") is False
    # Von Hand aus → nach 30 min Warnung
    await setzen(hass, PUMPE, "off")
    await warten(hass, minutes=31)
    assert any("seit 30 min ausgeschaltet" in m or "seit 31 min" in m for m in meldungen(hass))
    assert zustand(hass, "binary_sensor.aquarium_filterpumpe_stoerung") is True
    await setzen(hass, PUMPE, "on")
    await setzen(hass, STOERUNG, "on")
    assert any("Motor blockiert" in m for m in meldungen(hass))


async def test_filterreinigung_erinnerung() -> None:
    hass = aquarium(25.0)
    await einrichten(hass)
    await entitaet(hass, "date.aquarium_filter_zuletzt_gereinigt").async_set_value(date(2026, 10, 30))
    assert zustand(hass, "sensor.aquarium_filterreinigung_naechste") == "27.11.2026"
    assert entitaet(hass, "sensor.aquarium_filterreinigung_naechste").extra_state_attributes["datum"] == "2026-11-27"
    assert zustand(hass, "sensor.aquarium_filterreinigung") == "morgen"
    ha_attrappe.UHR.stellen(ortszeit(26, 18, 0, 30))
    hass.minute()
    await laufen_lassen()
    assert any("bald fällig" in m for m in meldungen(hass))
    ha_attrappe.UHR.stellen(ortszeit(27, 18, 0, 30))
    hass.minute()
    await laufen_lassen()
    assert any("heute fällig" in m for m in meldungen(hass))
    assert zustand(hass, "binary_sensor.aquarium_filterreinigung_faellig") is True
    await entitaet(hass, "button.aquarium_filter_gereinigt").async_press()
    assert zustand(hass, "sensor.aquarium_filterreinigung") == "in 4 Wochen"
    attribute = entitaet(hass, "sensor.aquarium_filterreinigung").extra_state_attributes
    assert attribute["tage"] == 28 and attribute["wochen"] == 4.0


async def test_filterbecken_ohne_futterpause_mit_matten_reihum() -> None:
    hass = aquarium(25.0)
    optionen = {**GRUND_OPTIONEN, "filterpumpe": PUMPE, "filterart": "filterbecken", "filter_matten": 4}
    await einrichten(hass, optionen)
    # Keine Fütterungspause beim Filterbecken, Zyklus in Monaten, ein Datum je Matte
    assert "switch.aquarium_futterpause" not in hass.entitaeten
    assert "number.aquarium_futterpause_dauer" not in hass.entitaeten
    assert "number.aquarium_filter_intervall" not in hass.entitaeten
    assert "date.aquarium_filter_zuletzt_gereinigt" not in hass.entitaeten
    await entitaet(hass, "number.aquarium_filter_intervall_monate").async_set_native_value(10)
    await entitaet(hass, "date.aquarium_filtermatte_1_gereinigt").async_set_value(date(2025, 2, 1))
    await entitaet(hass, "date.aquarium_filtermatte_2_gereinigt").async_set_value(date(2025, 12, 1))
    await entitaet(hass, "date.aquarium_filtermatte_3_gereinigt").async_set_value(date(2024, 3, 1))
    await entitaet(hass, "date.aquarium_filtermatte_4_gereinigt").async_set_value(date(2024, 6, 1))
    # Letzte Reinigung 1.12.2025 + 10 Monate; dran ist die am längsten nicht gereinigte Matte 3
    assert zustand(hass, "sensor.aquarium_filterreinigung_naechste") == "01.10.2026"
    assert zustand(hass, "sensor.aquarium_filterreinigung").startswith("Matte 3 seit")
    attribute = entitaet(hass, "sensor.aquarium_filterreinigung").extra_state_attributes
    assert attribute["naechste_matte"] == 3 and attribute["intervall_monate"] == 10
    ha_attrappe.UHR.stellen(ortszeit(26, 18, 0, 30))
    hass.minute()
    await laufen_lassen()
    assert any("überfällig" in m and "Dran ist Matte 3" in m for m in meldungen(hass))
    await entitaet(hass, "button.aquarium_filter_gereinigt").async_press()
    assert zustand(hass, "date.aquarium_filtermatte_3_gereinigt") == date(2026, 11, 26)
    assert zustand(hass, "sensor.aquarium_filterreinigung") == "Matte 4 in 10 Monaten"
    assert zustand(hass, "sensor.aquarium_filterreinigung_naechste") == "26.09.2027"
    # Pumpe aus → keine Fütterungspause, nach der Warnzeit Meldung wie immer
    await setzen(hass, PUMPE, "off")
    await warten(hass, minutes=31)
    assert any("Filterpumpe ist seit" in m for m in meldungen(hass))


async def test_von_einer_auf_mehrere_matten() -> None:
    hass = aquarium(25.0)
    entry = await einrichten(hass)
    await entitaet(hass, "date.aquarium_filter_zuletzt_gereinigt").async_set_value(date(2026, 11, 1))
    from custom_components import pebs_aquarium

    assert await pebs_aquarium.async_unload_entry(hass, entry)
    gespeichert = ha_attrappe.Store.daten["pebs_aquarium.eintrag1"]
    hass2 = aquarium(25.0)
    await einrichten(hass2, {**GRUND_OPTIONEN, "filter_matten": 3}, gespeichert)
    assert zustand(hass2, "date.aquarium_filtermatte_1_gereinigt") == date(2026, 11, 1)
    assert zustand(hass2, "sensor.aquarium_filterreinigung") == "Matte 2 in 3 Tagen"
    assert "switch.aquarium_futterpause" not in hass2.entitaeten  # ohne Pumpe keine Fütterungspause


# ---------------------------------------------------------------- Licht und CO2


async def test_lichtplan_mit_dimmrampe() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 10, 50))  # Donnerstag
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE]})
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    assert hass.states.get(LAMPE).state == "off"
    await warten(hass, minutes=25)  # 11:15
    assert hass.states.get(LAMPE).state == "on"
    assert hass.services.gefiltert("light", "turn_on")[-1]["brightness_pct"] == 50
    assert hass.services.gefiltert("light", "turn_on")[-1]["transition"] == 19
    await warten(hass, minutes=60)
    assert hass.services.gefiltert("light", "turn_on")[-1]["brightness_pct"] == 100
    ha_attrappe.UHR.stellen(ortszeit(26, 20, 0, 10))
    hass.minute()
    await laufen_lassen()
    assert hass.states.get(LAMPE).state == "off"
    attribute = entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes
    assert attribute["heute"] == "11:00–20:00" and attribute["morgen"] == "11:00–20:00"


async def test_co2_mit_licht_und_ph() -> None:
    ha_attrappe.UHR.stellen(ortszeit(28, 8, 30))  # Samstag: Licht 10–21 Uhr
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "co2": CO2, "ph_sensor": PH})
    await entitaet(hass, "switch.aquarium_co2_automatik").async_turn_on()
    await laufen_lassen()
    assert hass.states.get(CO2).state == "off"
    await warten(hass, minutes=31)  # 9:01 = 1 h vor Licht an
    assert hass.states.get(CO2).state == "on"
    await setzen(hass, PH, 6.7)  # unter Ziel 6,8 − 0,1
    assert hass.states.get(CO2).state == "off"
    await setzen(hass, PH, 6.9)
    assert hass.states.get(CO2).state == "on"
    await setzen(hass, PH, 6.1)  # Alarm
    assert hass.states.get(CO2).state == "off"
    assert zustand(hass, "binary_sensor.aquarium_ph_alarm") is True
    assert any("pH zu niedrig" in m for m in meldungen(hass))
    assert entitaet(hass, "sensor.aquarium_co2_plan").native_value == "09:00–20:00"


async def test_co2_eigener_plan_mit_mehreren_zeiten() -> None:
    """Eigener CO2-Plan unabhängig vom Licht: beliebig viele Zeiten, Werktag und Wochenende getrennt."""
    ha_attrappe.UHR.stellen(ortszeit(26, 5, 58))
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "co2": CO2, "co2_modus": "zeitplan"})
    await entitaet(hass, "text.aquarium_co2_plan_werktag").async_set_value("6:00-9:00, 10:00 - 12:00; 15:00–22:00")
    await entitaet(hass, "text.aquarium_co2_plan_wochenende").async_set_value("08:00–22:00")
    assert zustand(hass, "text.aquarium_co2_plan_werktag") == "06:00–09:00, 10:00–12:00, 15:00–22:00"
    with pytest.raises(ha_attrappe.ServiceValidationError):
        await entitaet(hass, "text.aquarium_co2_plan_werktag").async_set_value("22:00–06:00")
    await entitaet(hass, "switch.aquarium_co2_automatik").async_turn_on()
    await laufen_lassen()
    assert hass.states.get(CO2).state == "off"
    assert entitaet(hass, "sensor.aquarium_co2_plan").native_value == "06:00–09:00, 10:00–12:00, 15:00–22:00"
    for stunde, minute, erwartet in ((6, 1, "on"), (9, 0, "off"), (10, 0, "on"), (12, 0, "off"), (15, 0, "on"), (22, 0, "off")):
        ha_attrappe.UHR.stellen(ortszeit(26, stunde, minute, 30))
        hass.minute()
        await laufen_lassen()
        assert hass.states.get(CO2).state == erwartet, (stunde, minute)
    assert entitaet(hass, "sensor.aquarium_co2_plan").extra_state_attributes["morgen"] == "06:00–09:00, 10:00–12:00, 15:00–22:00"


async def test_co2_45_min_vor_licht_an_60_min_vor_licht_aus() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "co2": CO2, "licht_dimmbar": [LAMPE]})
    await entitaet(hass, "text.aquarium_lichtplan_werktag").async_set_value("06:00–13:00, 15:00–23:30")
    await entitaet(hass, "text.aquarium_lichtplan_wochenende").async_set_value("08:45–23:30")
    await entitaet(hass, "number.aquarium_co2_vorlauf").async_set_native_value(45)
    await entitaet(hass, "number.aquarium_co2_frueher_aus").async_set_native_value(60)
    attribute = entitaet(hass, "sensor.aquarium_co2_plan").extra_state_attributes
    assert attribute["heute"] == "05:15–12:00, 14:15–22:30"  # Donnerstag
    assert zustand(hass, "sensor.aquarium_licht_dauer") == 15.5
    dauer = entitaet(hass, "sensor.aquarium_licht_dauer").extra_state_attributes
    assert dauer["werktag"] == 15.5 and dauer["wochenende"] == 14.75
    ha_attrappe.UHR.stellen(ortszeit(28, 12))  # Samstag
    assert entitaet(hass, "sensor.aquarium_co2_plan").native_value == "08:00–22:30"


# ---------------------------------------------------------------- Nachfüllen und Leckage


def _nf_optionen() -> dict:
    return {
        **GRUND_OPTIONEN,
        "nf_pumpe": NF_PUMPE,
        "nf_sensor": NF_SENSOR,
        "nf_sensor_hoch": NF_HOCH,
        "nf_foerdermenge": 36.0,
        "nf_max_laufzeit": 60,
        "nf_verzoegerung": 30,
        "nf_vorrat": 10.0,
        "leck_sensoren": [LECK],
        "leck_ausschalten": ["heizstab", "filterpumpe"],
        "filterpumpe": PUMPE,
    }


async def test_nachfuellen_ablauf() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, _nf_optionen())
    await entitaet(hass, "switch.aquarium_nachfuellautomatik").async_turn_on()
    await setzen(hass, NF_SENSOR, "on")
    assert hass.states.get(NF_PUMPE).state == "off"
    await warten(hass, seconds=31)
    assert hass.states.get(NF_PUMPE).state == "on"
    await warten(hass, seconds=20)
    await setzen(hass, NF_SENSOR, "off")
    assert hass.states.get(NF_PUMPE).state == "off"
    assert zustand(hass, "sensor.aquarium_nachfuellen_heute") == pytest.approx(0.2, abs=0.02)
    assert zustand(hass, "sensor.aquarium_nachfuellen_vorrat") == pytest.approx(9.8, abs=0.02)
    assert zustand(hass, "sensor.aquarium_nachfuellen_laeufe_heute") == 1


async def test_nachfuellen_hoechstlaufzeit_sperrt_und_meldet() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, _nf_optionen())
    await entitaet(hass, "switch.aquarium_nachfuellautomatik").async_turn_on()
    await setzen(hass, NF_SENSOR, "on")
    await warten(hass, seconds=31)
    assert hass.states.get(NF_PUMPE).state == "on"
    await warten(hass, seconds=61)
    assert hass.states.get(NF_PUMPE).state == "off"
    assert zustand(hass, "binary_sensor.aquarium_nachfuellen_gesperrt") is True
    assert any("Nachfüllautomatik gesperrt" in m for m in meldungen(hass))
    await warten(hass, minutes=120)
    assert hass.states.get(NF_PUMPE).state == "off"
    await entitaet(hass, "button.aquarium_nachfuellen_entsperren").async_press()
    assert zustand(hass, "binary_sensor.aquarium_nachfuellen_gesperrt") is False


async def test_ueberlaufschutz_stoppt() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, _nf_optionen())
    await entitaet(hass, "switch.aquarium_nachfuellautomatik").async_turn_on()
    await setzen(hass, NF_SENSOR, "on")
    await warten(hass, seconds=31)
    await setzen(hass, NF_HOCH, "on")
    assert hass.states.get(NF_PUMPE).state == "off"
    assert zustand(hass, "binary_sensor.aquarium_nachfuellen_gesperrt") is True  # Widerspruch


async def test_leckage_alarm() -> None:
    hass = aquarium(23.0)
    await einrichten(hass, _nf_optionen())
    await entitaet(hass, "switch.aquarium_nachfuellautomatik").async_turn_on()
    assert hass.states.get(HEIZ).state == "on"
    await setzen(hass, LECK, "on")
    assert zustand(hass, "binary_sensor.aquarium_leckage") is True
    assert hass.states.get(HEIZ).state == "off"
    assert hass.states.get(PUMPE).state == "off"
    assert any("LECKAGE" in m for m in meldungen(hass))
    with pytest.raises(ha_attrappe.ServiceValidationError):
        await entitaet(hass, "button.aquarium_leckage_quittieren").async_press()
    await setzen(hass, LECK, "off")
    assert any("wieder trocken" in m for m in meldungen(hass))
    assert hass.states.get(HEIZ).state == "off"  # bleibt aus bis zum Quittieren
    await entitaet(hass, "button.aquarium_leckage_quittieren").async_press()
    await laufen_lassen()
    assert hass.states.get(HEIZ).state == "on"
    assert hass.states.get(PUMPE).state == "on"
    assert zustand(hass, "binary_sensor.aquarium_nachfuellen_gesperrt") is False


async def test_nachfuellpumpe_nach_neustart_aus() -> None:
    hass = aquarium(25.0)
    hass.states.setzen(NF_PUMPE, "on")
    await einrichten(hass, _nf_optionen())
    assert hass.states.get(NF_PUMPE).state == "off"


# ---------------------------------------------------------------- Dünger


async def test_duenger_verbrauch_und_meldung() -> None:
    hass = aquarium(25.0)
    optionen = {
        **GRUND_OPTIONEN,
        "duenger_1_name": "Eisen",
        "duenger_1_rest": DUENGER_REST,
        "duenger_1_menge": DUENGER_MENGE,
        "duenger_1_behaelter": 500,
        "duenger_1_warnung": 20,
        "duenger_2_name": "NPK",
        "duenger_2_menge": DUENGER_2_MENGE,
        "duenger_2_behaelter": 250,
    }
    await einrichten(hass, optionen)
    await setzen(hass, DUENGER_MENGE, 102)
    assert zustand(hass, "sensor.aquarium_duenger_1_heute") == 2.0
    assert zustand(hass, "sensor.aquarium_duenger_1_gesamt") == 2.0
    assert entitaet(hass, "sensor.aquarium_duenger_1_letzte_dosierung").extra_state_attributes["menge_ml"] == 2.0
    assert any("Eisen: 2,0 ml dosiert" in m for m in logbuch(hass))
    await setzen(hass, DUENGER_REST, 90)
    assert zustand(hass, "sensor.aquarium_duenger_1_fuellstand") == 18.0
    assert any("Eisen fast leer" in m for m in meldungen(hass))
    # Berechneter Füllstand (ohne Restmengen-Sensor)
    await setzen(hass, DUENGER_2_MENGE, 5)
    assert zustand(hass, "sensor.aquarium_duenger_2_rest") == 245.0
    await setzen(hass, DUENGER_2_MENGE, 0)  # Tageszähler zurückgesetzt
    await setzen(hass, DUENGER_2_MENGE, 5)
    assert zustand(hass, "sensor.aquarium_duenger_2_rest") == 240.0
    await entitaet(hass, "button.aquarium_duenger_2_aufgefuellt").async_press()
    assert zustand(hass, "sensor.aquarium_duenger_2_rest") == 250.0


# ---------------------------------------------------------------- Erreichbarkeit


async def test_nicht_erreichbar_mit_diagnose_zaehler_und_meldung(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    hass = aquarium(25.0)
    hass.registry_eintraege[KUEHL] = ha_attrappe.RegistryEintrag(KUEHL, device_id="geraet1", config_entry_id="sonoff")
    hass.registry_eintraege["sensor.s26_signal"] = ha_attrappe.RegistryEintrag("sensor.s26_signal", device_id="geraet1", config_entry_id="sonoff")
    hass.states.setzen("sensor.s26_signal", -84, {"unit_of_measurement": "dBm"})
    hass.geraete["geraet1"] = ha_attrappe.Geraet("geraet1", "S26 Steckdosenleiste")
    await einrichten(hass)
    await setzen(hass, KUEHL, "unavailable")
    await setzen(hass, "sensor.s26_signal", "unavailable")
    await warten(hass, minutes=1)
    assert zustand(hass, "binary_sensor.aquarium_nicht_erreichbar") is True
    assert any("komplett offline" in r.message for r in caplog.records)
    assert not any("nicht erreichbar" in m for m in meldungen(hass))
    await warten(hass, minutes=4)
    assert any("Kühlung" in m and "nicht erreichbar" in m and "komplett offline" in m for m in meldungen(hass))
    await setzen(hass, KUEHL, "off")
    await warten(hass, minutes=1)  # Meldungen werden im Takt gebündelt
    assert any("wieder erreichbar" in m for m in meldungen(hass))
    assert zustand(hass, "sensor.aquarium_ausfaelle_heute") == 1
    assert zustand(hass, "sensor.aquarium_ausfalldauer_heute") == pytest.approx(5.0, abs=0.6)
    letzter = entitaet(hass, "sensor.aquarium_letzter_ausfall").extra_state_attributes
    assert letzter["entitaet"] == KUEHL and letzter["laeuft_noch"] is False
    geraete = entitaet(hass, "sensor.aquarium_ausfaelle_heute").extra_state_attributes["geraete"]
    assert {g["entitaet"] for g in geraete} >= {TEMP, HEIZ, KUEHL}


async def test_meldungen_je_geraet_gebuendelt() -> None:
    hass = aquarium(25.0)
    for eid in (HEIZ, KUEHL):
        hass.registry_eintraege[eid] = ha_attrappe.RegistryEintrag(eid, device_id="leiste", config_entry_id="sonoff")
    hass.geraete["leiste"] = ha_attrappe.Geraet("leiste", "S26 Steckdosenleiste")
    await einrichten(hass)
    await setzen(hass, HEIZ, "unavailable")
    await setzen(hass, KUEHL, "unavailable")
    await warten(hass, minutes=6)
    nicht_erreichbar = [m for m in meldungen(hass) if "nicht erreichbar" in m]
    assert len(nicht_erreichbar) == 1
    assert "S26 Steckdosenleiste" in nicht_erreichbar[0] and "Heizstab" in nicht_erreichbar[0] and "Kühlung" in nicht_erreichbar[0]
    await setzen(hass, HEIZ, "off")
    await setzen(hass, KUEHL, "off")
    await warten(hass, minutes=1)
    assert len([m for m in meldungen(hass) if "wieder erreichbar" in m]) == 1
    assert zustand(hass, "sensor.aquarium_ausfaelle_heute") == 2


async def test_temperatursensor_ausfall_wird_nicht_doppelt_gemeldet() -> None:
    hass = aquarium(25.0)
    await einrichten(hass)
    await setzen(hass, TEMP, "unavailable")
    await warten(hass, minutes=10)
    nachrichten = meldungen(hass)
    assert sum("Temperatursensor" in m for m in nachrichten) == 1


# ---------------------------------------------------------------- Speichern


async def test_zustand_bleibt_nach_neustart_erhalten() -> None:
    hass = aquarium(25.0)
    entry = await einrichten(hass, {**GRUND_OPTIONEN, "heizstab_zaehler": HEIZ_ZAEHLER})
    await entitaet(hass, "select.aquarium_kuehlung_modus").async_select_option("aus")
    await entitaet(hass, "number.aquarium_hoechsttemperatur").async_set_native_value(27.5)
    await setzen(hass, HEIZ_ZAEHLER, 12.0)
    from custom_components import pebs_aquarium

    assert await pebs_aquarium.async_unload_entry(hass, entry)
    gespeichert = ha_attrappe.Store.daten["pebs_aquarium.eintrag1"]
    hass2 = aquarium(25.0)
    hass2.states.setzen(HEIZ_ZAEHLER, 12.5, {"device_class": "energy", "unit_of_measurement": "kWh"})
    await einrichten(hass2, {**GRUND_OPTIONEN, "heizstab_zaehler": HEIZ_ZAEHLER}, gespeichert)
    assert zustand(hass2, "select.aquarium_kuehlung_modus") == "aus"
    assert zustand(hass2, "number.aquarium_hoechsttemperatur") == 27.5
    # Verbrauch während des Neustarts zählt mit
    assert zustand(hass2, "sensor.aquarium_heizstab_energie") == 2.5


async def test_entitaeten_ids_deutsch_und_vollstaendig() -> None:
    hass = aquarium(25.0)
    optionen = {
        **_nf_optionen(),
        "temperatur_2": TEMP_2,
        "raumtemperatur": RAUM,
        "heizstab_zaehler": HEIZ_ZAEHLER,
        "beleuchtung": LICHT,
        "beleuchtung_watt": 30,
        "licht_dimmbar": [LAMPE],
        "co2": CO2,
        "ph_sensor": PH,
        "duenger_1_name": "Eisen",
        "duenger_1_menge": DUENGER_MENGE,
        "duenger_1_behaelter": 500,
    }
    await einrichten(hass, optionen)
    for eid in (
        "sensor.aquarium_status",
        "switch.aquarium_lichtautomatik",
        "text.aquarium_lichtplan_werktag",
        "number.aquarium_ph_ziel",
        "sensor.aquarium_duenger_1_fuellstand",
        "button.aquarium_duenger_1_aufgefuellt",
        "binary_sensor.aquarium_leckage",
        "sensor.aquarium_gesamt_kosten_jahr",
    ):
        assert eid in hass.entitaeten, eid
    assert entitaet(hass, "sensor.aquarium_duenger_1_fuellstand")._attr_translation_placeholders == {"name": "Eisen"}
    assert len(hass.entitaeten) > 100


async def test_alle_rollen_haben_texte() -> None:
    gesamt = "sensor.aqua_gesamt_energie"
    hass = aquarium(25.0)
    hass.states.setzen(gesamt, 1.0, {"device_class": "energy", "unit_of_measurement": "kWh"})
    optionen = {
        **GRUND_OPTIONEN, "temperatur_2": TEMP_2, "raumtemperatur": RAUM, "heizstab_zaehler": HEIZ_ZAEHLER,
        "kuehlung_zaehler": KUEHL_LEISTUNG, "beleuchtung": LICHT, "licht_dimmbar": [LAMPE], "filterpumpe": PUMPE,
        "filterpumpe_stufe": STUFE, "filterpumpe_stoerungen": [STOERUNG], "co2": CO2, "ph_sensor": PH,
        "nf_pumpe": NF_PUMPE, "nf_sensor": NF_SENSOR, "nf_sensor_hoch": NF_HOCH, "leck_sensoren": [LECK],
        "duenger_1_name": "Eisen", "duenger_1_rest": DUENGER_REST, "gesamt_zaehler": gesamt,
    }
    await einrichten(hass, optionen)
    for geraet in entitaet(hass, "sensor.aquarium_ausfaelle_heute").extra_state_attributes["geraete"]:
        assert "rolle_" not in geraet["name"], geraet["name"]


async def test_heizt_kuehlt_zeigen_an_aus() -> None:
    """Ohne Geräteklasse „Wärme“/„Kälte“ – sonst zeigt Home Assistant „Normal“ statt „Aus“."""
    hass = aquarium(25.0)
    await einrichten(hass)
    for eid in ("binary_sensor.aquarium_heizstab_laeuft", "binary_sensor.aquarium_kuehlung_laeuft"):
        assert entitaet(hass, eid).entity_description.device_class is None


async def test_wasserwechsel_liste_mit_formular() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "liter": 800})
    auswahl = entitaet(hass, "select.aquarium_wasserwechsel_eintrag")
    assert auswahl.current_option == "Neuer Wasserwechsel"
    # Neuer Eintrag: Datum und Prozent ins Formular, dann speichern
    await entitaet(hass, "date.aquarium_wasserwechsel_datum").async_set_value(date(2026, 11, 20))
    await entitaet(hass, "number.aquarium_wasserwechsel_prozent").async_set_native_value(35)
    await entitaet(hass, "button.aquarium_wasserwechsel_speichern").async_press()
    await entitaet(hass, "number.aquarium_wasserwechsel_prozent").async_set_native_value(25)
    await entitaet(hass, "button.aquarium_wasserwechsel_speichern").async_press()  # heute
    assert zustand(hass, "sensor.aquarium_wasserwechsel_letzter") == "26.11.2026"
    assert zustand(hass, "sensor.aquarium_wasserwechsel_30_tage") == 60
    attribute = entitaet(hass, "sensor.aquarium_wasserwechsel_letzter").extra_state_attributes
    assert attribute["liter"] == 200 and [e["prozent"] for e in attribute["eintraege"]] == [25, 35]
    assert auswahl.options == ["Neuer Wasserwechsel", "26.11.2026 – 25 %", "20.11.2026 – 35 %"]
    # Ändern: Eintrag wählen → Formular zeigt seine Werte
    await auswahl.async_select_option("20.11.2026 – 35 %")
    assert zustand(hass, "date.aquarium_wasserwechsel_datum") == date(2026, 11, 20)
    assert zustand(hass, "number.aquarium_wasserwechsel_prozent") == 35
    await entitaet(hass, "number.aquarium_wasserwechsel_prozent").async_set_native_value(40)
    await entitaet(hass, "button.aquarium_wasserwechsel_speichern").async_press()
    assert auswahl.options[2] == "20.11.2026 – 40 %"
    assert auswahl.current_option == "Neuer Wasserwechsel"
    # Löschen nur mit Auswahl
    with pytest.raises(ha_attrappe.ServiceValidationError):
        await entitaet(hass, "button.aquarium_wasserwechsel_loeschen").async_press()
    await auswahl.async_select_option("26.11.2026 – 25 %")
    await entitaet(hass, "button.aquarium_wasserwechsel_loeschen").async_press()
    assert zustand(hass, "sensor.aquarium_wasserwechsel_letzter") == "20.11.2026"
    assert zustand(hass, "sensor.aquarium_wasserwechsel_tage_seit") == 6
    # Erinnerung, wenn ein Intervall gesetzt ist
    await entitaet(hass, "number.aquarium_wasserwechsel_intervall").async_set_native_value(7)
    assert zustand(hass, "sensor.aquarium_wasserwechsel_naechster") == "27.11.2026"
    assert entitaet(hass, "sensor.aquarium_wasserwechsel_naechster").extra_state_attributes["datumsformat"] == "%d.%m.%Y"
    ha_attrappe.UHR.stellen(ortszeit(27, 18, 0, 30))
    hass.minute()
    await laufen_lassen()
    assert any("Wasserwechsel ist heute fällig" in m for m in meldungen(hass))



async def test_abkuehlrate_lernen_und_prognose() -> None:
    hass = aquarium(24.6)
    await einrichten(hass, {**GRUND_OPTIONEN, "raumtemperatur": RAUM})  # Raum 21 °C
    # Heizstab und Kühlung aus: Ruhephase; nach 2 h 0,3 K kälter
    await warten(hass, minutes=30)
    await setzen(hass, TEMP, 24.5)
    await warten(hass, minutes=60)
    await setzen(hass, TEMP, 24.3)
    await warten(hass, minutes=40)
    await setzen(hass, TEMP, 24.2)
    rate = zustand(hass, "sensor.aquarium_abkuehlrate")
    assert rate is not None and 0.1 < rate < 0.3
    attribute = entitaet(hass, "sensor.aquarium_abkuehlrate").extra_state_attributes
    assert attribute["messungen"] >= 1 and attribute["k_pro_stunde"] > 0
    # Prognose, wann die Mindesttemperatur (24,0 °C) erreicht ist
    assert zustand(hass, "sensor.aquarium_minimum_erreicht") is not None


async def test_licht_von_hand_gedimmt_mit_helligkeit_und_rueckkehr_zum_plan() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 21, 0))  # nach dem Plan 11–20 Uhr
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE]})
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await entitaet(hass, "number.aquarium_licht_hand_helligkeit").async_set_native_value(60)
    await laufen_lassen()
    assert hass.states.get(LAMPE).state == "off"
    # Von Hand an: in 10 min (Dimmzeit) auf 60 %, nach 60 min zurück zum Plan (aus)
    await entitaet(hass, "switch.aquarium_beleuchtung").async_turn_on()
    await laufen_lassen()
    await warten(hass, minutes=5)
    assert 20 <= hass.services.gefiltert("light", "turn_on")[-1]["brightness_pct"] <= 40
    await warten(hass, minutes=6)
    assert hass.services.gefiltert("light", "turn_on")[-1]["brightness_pct"] == 60
    attribute = entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes
    assert attribute["handbetrieb"] == "an" and attribute["handbetrieb_bis"].startswith("2026-11-26T22:00")
    # Helligkeit während des Handbetriebs ändern → sanft dorthin
    await entitaet(hass, "number.aquarium_licht_hand_helligkeit").async_set_native_value(80)
    await warten(hass, minutes=11)
    assert hass.services.gefiltert("light", "turn_on")[-1]["brightness_pct"] == 80
    await warten(hass, minutes=40)  # 22:00 Handbetrieb vorbei → in 10 min herunter
    await warten(hass, minutes=12)
    assert hass.states.get(LAMPE).state == "off"
    assert zustand(hass, "sensor.aquarium_beleuchtungsdauer_tag") > 1.0


async def test_licht_von_hand_ohne_automatik() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE]})
    await entitaet(hass, "switch.aquarium_beleuchtung").async_turn_on()
    await warten(hass, minutes=11)
    assert hass.services.gefiltert("light", "turn_on")[-1]["brightness_pct"] == 100
    anzahl = len(hass.services.gefiltert("light", "turn_on"))
    await warten(hass, minutes=30)  # danach keine weiteren Befehle – bleibt, bis du wieder schaltest
    assert len(hass.services.gefiltert("light", "turn_on")) == anzahl
    await entitaet(hass, "switch.aquarium_beleuchtung").async_turn_off()
    await warten(hass, minutes=11)
    assert hass.states.get(LAMPE).state == "off"


async def test_alte_zeiten_werden_zu_plaenen() -> None:
    gespeichert = {
        "einstellungen": {},
        "zeiten": {
            "co2_an_werktag": "06:00:00", "co2_aus_werktag": "22:00:00",
            "co2_an_wochenende": "06:00:00", "co2_aus_wochenende": "22:00:00",
            "co2_pause_von": "12:00:00", "co2_pause_bis": "15:00:00",
        },
    }
    hass = aquarium(25.0)
    await einrichten(hass, {**GRUND_OPTIONEN, "co2": CO2, "co2_modus": "zeitplan"}, gespeichert)
    assert zustand(hass, "text.aquarium_co2_plan_werktag") == "06:00–12:00, 15:00–22:00"
    assert zustand(hass, "text.aquarium_co2_plan_wochenende") == "06:00–12:00, 15:00–22:00"
