"""Einrichtungs- und Einstellungsseiten."""

from __future__ import annotations

from conftest import HEIZ, HEIZ_ZAEHLER, KUEHL, LICHT, NF_PUMPE, NF_SENSOR, PUMPE, TEMP, TEMP_2, aquarium
import ha_attrappe

from custom_components.pebs_aquarium import config_flow
from custom_components.pebs_aquarium.const import SEITEN


def _flow(hass: ha_attrappe.FakeHass) -> config_flow.AquariumConfigFlow:
    flow = config_flow.AquariumConfigFlow()
    flow.hass = hass
    return flow


def _optionen_flow(hass: ha_attrappe.FakeHass, optionen: dict) -> config_flow.AquariumOptionsFlow:
    flow = config_flow.AquariumOptionsFlow()
    flow.hass = hass
    flow.config_entry = ha_attrappe.ConfigEntry(hass, optionen)
    return flow


async def test_einrichtung_ueber_menue() -> None:
    hass = aquarium()
    flow = _flow(hass)
    form = await flow.async_step_user()
    assert form["type"] == "form" and form["step_id"] == "user"
    menue = await flow.async_step_user({"name": "Aquarium", "temperatur": TEMP, "liter": 120})
    assert menue["type"] == "menu" and "fertig" in menue["menu_options"] and "temperatur" not in menue["menu_options"]
    form = await flow.async_step_heizen_kuehlen()
    assert form["step_id"] == "heizen_kuehlen"
    await flow.async_step_heizen_kuehlen({"heizstab": HEIZ, "heizstab_watt": 100, "kuehlung": KUEHL, "kuehlung_watt": 5})
    await flow.async_step_duenger({"kanal_1": {"name": "Eisen", "behaelter": 500, "warnung": 20}, "kanal_2": {"behaelter": 0, "warnung": 20}})
    ergebnis = await flow.async_step_fertig()
    assert ergebnis["type"] == "create_entry" and ergebnis["title"] == "Aquarium"
    optionen = ergebnis["options"]
    assert optionen["temperatur"] == TEMP and optionen["heizstab"] == HEIZ and optionen["liter"] == 120
    assert optionen["duenger_1_name"] == "Eisen" and "duenger_2_name" not in optionen


async def test_gleiche_steckdose_und_sensoren_abgelehnt() -> None:
    hass = aquarium()
    flow = _flow(hass)
    form = await flow.async_step_user({"name": "A", "temperatur": TEMP, "temperatur_2": TEMP, "liter": 0})
    assert form["errors"] == {"temperatur_2": "gleicher_sensor"}
    await flow.async_step_user({"name": "A", "temperatur": TEMP, "temperatur_2": TEMP_2, "liter": 0})
    form = await flow.async_step_heizen_kuehlen({"heizstab": HEIZ, "kuehlung": HEIZ, "heizstab_watt": 0, "kuehlung_watt": 0})
    assert form["errors"] == {"kuehlung": "gleiche_steckdose"}
    await flow.async_step_heizen_kuehlen({"heizstab": HEIZ, "heizstab_zaehler": HEIZ_ZAEHLER, "heizstab_watt": 0, "kuehlung_watt": 0})
    form = await flow.async_step_beleuchtung({"beleuchtung": HEIZ, "beleuchtung_zaehler": HEIZ_ZAEHLER, "beleuchtung_watt": 0, "licht_zeitquelle": "uhrzeit", "licht_versatz_an": 0, "licht_versatz_aus": 0})
    assert form["errors"] == {"beleuchtung": "gleiche_steckdose", "beleuchtung_zaehler": "gleicher_zaehler"}
    form = await flow.async_step_nachfuellen({"nf_pumpe": NF_PUMPE, "nf_niedrig_bei": "an", "nf_hoch_bei": "an"})
    assert form["errors"] == {"nf_sensor": "sensor_fehlt"}
    form = await flow.async_step_sicherheit({"plausibel_min": 20, "plausibel_max": 22})
    assert form["errors"] == {"plausibel_max": "bereich_ungueltig"}


async def test_steckdose_eines_anderen_aquariums() -> None:
    hass = aquarium()
    hass.config_entries.liste.append(ha_attrappe.ConfigEntry(hass, {"temperatur": TEMP, "filterpumpe": PUMPE}, entry_id="anderes"))
    flow = _optionen_flow(hass, {"temperatur": TEMP_2})
    form = await flow.async_step_filterpumpe({"filterpumpe": PUMPE, "filterpumpe_watt": 0})
    assert form["errors"] == {"filterpumpe": "schon_verwendet"}


async def test_einstellungen_aendern_und_leeren() -> None:
    hass = aquarium()
    flow = _optionen_flow(hass, {"temperatur": TEMP, "heizstab": HEIZ, "kuehlung": KUEHL, "beleuchtung": LICHT})
    menue = await flow.async_step_init()
    assert menue["type"] == "menu" and menue["menu_options"][-1] == "speichern"
    assert set(menue["menu_options"][:-1]) == set(SEITEN)
    # Kühlung entfernen (Feld geleert)
    await flow.async_step_heizen_kuehlen({"heizstab": HEIZ, "heizstab_watt": 100, "kuehlung_watt": 0})
    await flow.async_step_nachfuellen({"nf_pumpe": NF_PUMPE, "nf_sensor": NF_SENSOR, "nf_niedrig_bei": "aus", "nf_hoch_bei": "an"})
    ergebnis = await flow.async_step_speichern()
    daten = ergebnis["data"]
    assert "kuehlung" not in daten and daten["heizstab_watt"] == 100 and daten["beleuchtung"] == LICHT
    assert daten["nf_niedrig_bei"] == "aus"


async def test_formulare_zeigen_aktuelle_werte() -> None:
    hass = aquarium()
    flow = _optionen_flow(hass, {"temperatur": TEMP, "heizstab": HEIZ, "leck_ausschalten": ["heizstab"], "benachrichtigen": ["notify.mobile_app_handy"]})
    for seite in SEITEN:
        form = await getattr(flow, f"async_step_{seite}")()
        assert form["type"] == "form" and form["step_id"] == seite
        felder = {str(feld) for feld in form["data_schema"].schema}
        if seite == "duenger":
            assert felder == {"kanal_1", "kanal_2", "kanal_3", "kanal_4"}
        else:
            erwartet = set(SEITEN[seite])
            if seite == "benachrichtigung":
                assert felder <= erwartet
            else:
                assert felder == erwartet, seite
    form = await flow.async_step_heizen_kuehlen()
    marker = next(m for m in form["data_schema"].schema if str(m) == "heizstab")
    assert marker.description == {"suggested_value": HEIZ}
