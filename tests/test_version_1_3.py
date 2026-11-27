"""Version 1.3: Beleuchtungsdauer, Datumsformat aus den Einstellungen, Gruppen als Untergeräte, Lichtbefehl nachholen."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import types

from conftest import CO2, GRUND_OPTIONEN, LAMPE, PUMPE, aquarium, einrichten, entitaet, laufen_lassen, ortszeit, setzen, warten, zustand
import ha_attrappe
import pytest

from custom_components.pebs_aquarium import binary_sensor, button, number, sensor, switch
from custom_components.pebs_aquarium.bereiche import BEREICHE, HAUPTENTITAETEN, SYSTEM, bereich_fuer
from custom_components.pebs_aquarium.const import DOMAIN, PLAENE_STANDARD
from custom_components.pebs_aquarium.dauer import Dauerzaehler
from custom_components.pebs_aquarium.datum import datumsformat, kurzformat

Z = ha_attrappe.ZEITZONE


# ---------------------------------------------------------------- Beleuchtungsdauer


def test_dauerzaehler_perioden_und_vorperiode() -> None:
    z = Dauerzaehler()
    z.buchen(3600, datetime(2026, 11, 29, 20, 0, tzinfo=Z))  # Sonntag
    z.buchen(1800, datetime(2026, 11, 30, 8, 0, tzinfo=Z))  # Montag: neuer Tag, neue Woche
    assert z.periode("tag").sekunden == 1800 and z.periode("tag").vor_sekunden == 3600
    assert z.periode("woche").sekunden == 1800 and z.periode("woche").vor_schluessel == "2026-W48"
    assert z.periode("monat").sekunden == 5400 and z.periode("jahr").sekunden == 5400
    # Kurz vor Mitternacht gemessen, aber erst danach gebucht: zählt zum Vortag
    z.buchen(600, datetime(2026, 11, 29, 23, 59, tzinfo=Z))
    assert z.periode("tag").vor_sekunden == 4200 and z.periode("tag").sekunden == 1800
    z.buchen(60, datetime(2026, 12, 1, 0, 5, tzinfo=Z))
    assert z.periode("monat").schluessel == "2026-12" and z.periode("monat").vor_sekunden == 6000
    assert Dauerzaehler.aus_dict(z.als_dict()).als_dict() == z.als_dict()


def test_durchschnitt_je_tag() -> None:
    z = Dauerzaehler()
    for tag in (23, 24, 25):  # Mo–Mi je 15 h
        z.buchen(15 * 3600, datetime(2026, 11, tag, 12, tzinfo=Z))
    z.buchen(3 * 3600, datetime(2026, 11, 26, 9, tzinfo=Z))  # Donnerstag läuft noch
    jetzt = datetime(2026, 11, 26, 10, tzinfo=Z)
    assert z.schnitt_pro_tag("woche", jetzt) == 15 * 3600
    assert z.schnitt_pro_tag("tag", jetzt) is None
    # Gezählt erst seit dem 23.: der Monat teilt durch 3 volle Tage, nicht durch 25
    assert z.schnitt_pro_tag("monat", jetzt) == 15 * 3600


async def test_beleuchtungsdauer_ueber_mitternacht_und_wochenwechsel() -> None:
    ha_attrappe.UHR.stellen(ortszeit(29, 22, 0))  # Sonntag 22:00
    hass = aquarium()
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE]})
    await setzen(hass, LAMPE, "on", {"brightness": 255, "supported_features": 32})
    await warten(hass, hours=3)  # bis Montag 01:00
    assert zustand(hass, "sensor.aquarium_beleuchtungsdauer_tag") == pytest.approx(1.0, abs=0.03)
    tag = entitaet(hass, "sensor.aquarium_beleuchtungsdauer_tag")
    assert tag.extra_state_attributes["vorperiode"] == pytest.approx(2.0, abs=0.03)
    assert tag.extra_state_attributes["vorperiode_schluessel"] == "2026-11-29"
    assert tag.extra_state_attributes["laut_plan"] == 9.0
    assert zustand(hass, "sensor.aquarium_beleuchtungsdauer_woche") == pytest.approx(1.0, abs=0.03)
    assert zustand(hass, "sensor.aquarium_beleuchtungsdauer_monat") == pytest.approx(3.0, abs=0.03)
    assert zustand(hass, "sensor.aquarium_beleuchtungsdauer_jahr") == pytest.approx(3.0, abs=0.03)
    assert entitaet(hass, "sensor.aquarium_beleuchtungsdauer_woche").last_reset == ortszeit(30, 0)
    # Aus: nichts kommt mehr dazu
    await setzen(hass, LAMPE, "off")
    await warten(hass, hours=1)
    assert zustand(hass, "sensor.aquarium_beleuchtungsdauer_jahr") == pytest.approx(3.0, abs=0.03)


async def test_beleuchtungsdauer_aus_version_1_2_uebernommen() -> None:
    hass = aquarium()
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE]},
                     {"LichtBaustein": {"an_heute_tag": "2026-11-26", "an_heute_s": 7200}})
    for art in ("tag", "woche", "monat", "jahr"):
        assert zustand(hass, f"sensor.aquarium_beleuchtungsdauer_{art}") == 2.0
    assert "sensor.aquarium_licht_an_heute" not in hass.entitaeten


# ---------------------------------------------------------------- Datumsformat


def test_datumsformat_nach_sprache_und_profil() -> None:
    assert datumsformat("de") == "%d.%m.%Y"
    assert datumsformat("de-CH") == "%d.%m.%Y"
    assert datumsformat("en") == "%m/%d/%Y"
    assert datumsformat("en-GB") == "%d/%m/%Y"
    assert datumsformat("sv") == "%Y-%m-%d"
    assert datumsformat("hu") == "%Y. %m. %d."
    assert datumsformat("en", "DMY") == "%d/%m/%Y"
    assert datumsformat("de", "YMD") == "%Y.%m.%d"
    assert datumsformat(None) == "%Y-%m-%d"
    assert kurzformat("%d.%m.%Y") == "%d.%m."
    assert kurzformat("%m/%d/%Y") == "%m/%d"
    assert kurzformat("%Y-%m-%d") == "%m-%d"
    assert kurzformat("%Y. %m. %d.") == "%m. %d."


async def test_datumsformat_aus_dem_profil_des_besitzers(tmp_path: Path) -> None:
    hass = aquarium()
    hass.config.config_dir = str(tmp_path)
    hass.auth.besitzer = types.SimpleNamespace(id="pit")
    (tmp_path / ".storage").mkdir()
    (tmp_path / ".storage" / "frontend.user_data_pit").write_text(json.dumps(
        {"version": 1, "key": "frontend.user_data_pit", "data": {"language": {"language": "en", "date_format": "DMY"}}}
    ))
    entry = await einrichten(hass, {**GRUND_OPTIONEN})
    st = entry.runtime_data
    assert st.datumsformat == "%d/%m/%Y" and st.datumsformat_kurz == "%d/%m"
    assert st.datum_text(datetime(2026, 11, 27)) == "27/11/2026"


async def test_ohne_profil_gilt_die_sprache_von_home_assistant() -> None:
    hass = aquarium()
    entry = await einrichten(hass, {**GRUND_OPTIONEN})
    assert entry.runtime_data.datumsformat == "%d.%m.%Y"
    auswahl = entitaet(hass, "select.aquarium_wasserwechsel_eintrag")
    await entitaet(hass, "button.aquarium_wasserwechsel_speichern").async_press()
    await laufen_lassen()
    assert auswahl.options[1].startswith("26.11.2026")


# ---------------------------------------------------------------- Gruppen als Untergeräte


def _alle_schluessel() -> set[str]:
    return (
        sensor.alle_schluessel() | binary_sensor.alle_schluessel() | button.alle_schluessel()
        | {b.key for b in switch.BESCHREIBUNGEN} | {b.key for b in number.BESCHREIBUNGEN}
        | {"heizstab_modus", "kuehlung_modus", "wasserwechsel_eintrag"}
        | {"filter_zuletzt_gereinigt", "filtermatte_gereinigt", "wasserwechsel_datum"} | set(PLAENE_STANDARD)
    )


def test_jede_entitaet_hat_ihre_gruppe() -> None:
    schluessel = _alle_schluessel()
    assert {bereich_fuer(k) for k in schluessel} == {*BEREICHE, SYSTEM}
    am_aquarium = {k for k in schluessel if bereich_fuer(k) == SYSTEM}
    assert am_aquarium == {
        "strompreis_aktuell", "strompreis", "ausfaelle_heute", "ausfaelle_gesamt", "ausfalldauer_heute",
        "ausfalldauer_gesamt", "letzter_ausfall", "nicht_erreichbar", *(k for k in schluessel if k.startswith("gesamt_")),
    }
    erwartet = {
        "wassertemperatur": "temperatur", "aufheizprognose": "heizen", "heizstab_energie_tag": "heizen",
        "kuehlung_modus": "kuehlen", "licht_dauer": "beleuchtung", "beleuchtungsdauer_jahr": "beleuchtung",
        "lichtplan_werktag": "beleuchtung", "ph_ziel": "co2", "co2_plan_wochenende": "co2",
        "futterpause_dauer": "filterpumpe", "filterreinigung_naechste": "wartung", "filtermatte_gereinigt": "wartung",
        "wasserwechsel_eintrag": "wartung", "duenger_reicht_noch": "duenger", "nachfuellautomatik": "nachfuellen",
        "wasserstand_niedrig": "nachfuellen", "leckage_quittieren": "leckage",
    }
    assert {k: bereich_fuer(k) for k in erwartet} == erwartet


async def test_untergeraete_mit_raum_und_label_des_aquariums() -> None:
    hass = aquarium()
    registry = ha_attrappe.DeviceRegistry(hass)
    haupt = registry.async_get_or_create(config_entry_id="eintrag1", identifiers={(DOMAIN, "eintrag1")}, name="Aquarium")
    registry.async_update_device(haupt.id, name_by_user="Pits Aquarium", area_id="dg_pit", labels={"aquarium"})
    entry = await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE], "co2": CO2, "filterpumpe": PUMPE})
    licht = entitaet(hass, "switch.aquarium_beleuchtung")
    assert licht._attr_device_info.identifiers == {(DOMAIN, "eintrag1_beleuchtung")}
    assert licht._attr_device_info.via_device_id == haupt.id  # ab HA 2026.11 über die Geräte-ID
    assert licht._attr_device_info.via_device is None
    assert licht._attr_device_info.name == "Pits Aquarium Beleuchtung"
    assert licht._attr_name is None  # stellt das Untergerät selbst dar
    assert ("switch", "beleuchtung") in HAUPTENTITAETEN
    assert entitaet(hass, "sensor.aquarium_ausfaelle_heute")._attr_device_info.identifiers == {(DOMAIN, "eintrag1")}
    unter = registry.async_get_device(identifiers={(DOMAIN, "eintrag1_beleuchtung")})
    assert unter is not None and unter.area_id == "dg_pit" and unter.labels == {"aquarium"}
    assert unter.via_device_id == haupt.id
    # Später woanders hingelegt: bleibt so (nur neue Untergeräte bekommen den Raum)
    registry.async_update_device(unter.id, area_id="wohnzimmer")
    entry.runtime_data.untergeraete_einrichten()
    assert unter.area_id == "wohnzimmer"
    assert "beleuchtung" in ha_attrappe.Store.daten["pebs_aquarium.eintrag1"]["untergeraete"]


async def test_plaene_und_filterdaten_unter_konfiguration() -> None:
    hass = aquarium()
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE]})
    assert entitaet(hass, "text.aquarium_lichtplan_werktag")._attr_entity_category == "config"
    assert entitaet(hass, "date.aquarium_filter_zuletzt_gereinigt")._attr_entity_category == "config"
    assert entitaet(hass, "date.aquarium_wasserwechsel_datum")._attr_entity_category is None


# ---------------------------------------------------------------- Lichtbefehl wiederholen und nachholen


async def _licht_an_nach_plan(hass: ha_attrappe.FakeHass, **optionen: object) -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14, 0))  # mitten in der Lichtzeit (Plan 11–20 Uhr)
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE], **optionen})
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await warten(hass, minutes=12)  # sanfter Übergang auf den Plan ist fertig


async def test_lichtbefehl_regelmaessig_wiederholen() -> None:
    hass = aquarium()
    await _licht_an_nach_plan(hass, licht_wiederholen=30)
    anzahl = len(hass.services.gefiltert("light", "turn_on"))
    await warten(hass, minutes=3)
    neu = hass.services.gefiltert("light", "turn_on")[anzahl:]
    assert 5 <= len(neu) <= 7 and all(d["brightness_pct"] == 100 for d in neu)


async def test_ohne_wiederholung_kein_dauerfeuer_aber_nachholen() -> None:
    hass = aquarium()
    await _licht_an_nach_plan(hass)
    anzahl = len(hass.services.gefiltert("light", "turn_on"))
    await warten(hass, minutes=3)
    assert len(hass.services.gefiltert("light", "turn_on")) == anzahl
    # Die Lampe fällt auf ihr eigenes Programm zurück (aus) – die Automatik schaltet sie wieder ein
    await setzen(hass, LAMPE, "off")
    await warten(hass, minutes=1)
    assert len(hass.services.gefiltert("light", "turn_on")) == anzahl + 1
    assert hass.states.get(LAMPE).state == "on"
    # Nicht erreichbar und zurück: Befehl erneut senden
    await setzen(hass, LAMPE, "unavailable")
    await setzen(hass, LAMPE, "off")
    await laufen_lassen()
    assert len(hass.services.gefiltert("light", "turn_on")) == anzahl + 2
