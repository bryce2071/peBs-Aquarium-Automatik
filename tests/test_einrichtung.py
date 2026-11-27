"""Einrichtungs- und Einstellungsseiten."""

from __future__ import annotations

from conftest import HEIZ, HEIZ_ZAEHLER, KUEHL, LICHT, NF_PUMPE, NF_SENSOR, PUMPE, TEMP, TEMP_2, aquarium
import ha_attrappe

from custom_components.pebs_aquarium import config_flow
from custom_components.pebs_aquarium.const import ABSCHNITTE, SEITEN


def _flow(hass: ha_attrappe.FakeHass) -> config_flow.AquariumConfigFlow:
    flow = config_flow.AquariumConfigFlow()
    flow.hass = hass
    return flow


def _optionen_flow(hass: ha_attrappe.FakeHass, optionen: dict) -> config_flow.AquariumOptionsFlow:
    flow = config_flow.AquariumOptionsFlow()
    flow.hass = hass
    flow.config_entry = ha_attrappe.ConfigEntry(hass, optionen)
    return flow


def _felder(form: dict) -> dict[str, set[str]]:
    """Abschnitte eines Formulars mit ihren Feldern."""
    return {str(m): {str(f) for f in a.schema.schema} for m, a in form["data_schema"].schema.items() if hasattr(a, "optionen")}


async def test_einrichtung_ueber_menue() -> None:
    hass = aquarium()
    flow = _flow(hass)
    form = await flow.async_step_user()
    assert form["type"] == "form" and form["step_id"] == "user"
    assert {str(m) for m in form["data_schema"].schema} == {"name", "sensoren", "konfiguration"}
    assert form["data_schema"].schema["konfiguration"].optionen == {"collapsed": True}
    menue = await flow.async_step_user({"name": "Aquarium", "sensoren": {"temperatur": TEMP}, "konfiguration": {"liter": 120}})
    assert menue["type"] == "menu" and "fertig" in menue["menu_options"] and "temperatur" not in menue["menu_options"]
    form = await flow.async_step_heizen()
    assert form["step_id"] == "heizen"
    assert _felder(form) == {"steuerung": {"heizstab"}, "sensoren": {"heizstab_zaehler"}, "konfiguration": {"heizstab_watt"}}
    await flow.async_step_heizen({"steuerung": {"heizstab": HEIZ}, "sensoren": {}, "konfiguration": {"heizstab_watt": 100}})
    await flow.async_step_kuehlen({"steuerung": {"kuehlung": KUEHL}, "konfiguration": {"kuehlung_watt": 5}})
    await flow.async_step_duenger({"kanal_1": {"name": "Eisen", "behaelter": 500, "warnung": 20}, "kanal_2": {"behaelter": 0, "warnung": 20}})
    ergebnis = await flow.async_step_fertig()
    assert ergebnis["type"] == "create_entry" and ergebnis["title"] == "Aquarium"
    optionen = ergebnis["options"]
    assert optionen["temperatur"] == TEMP and optionen["heizstab"] == HEIZ and optionen["liter"] == 120
    assert optionen["kuehlung"] == KUEHL and optionen["heizstab_watt"] == 100
    assert optionen["duenger_1_name"] == "Eisen" and "duenger_2_name" not in optionen


async def test_gleiche_steckdose_und_sensoren_abgelehnt() -> None:
    hass = aquarium()
    flow = _flow(hass)
    form = await flow.async_step_user({"name": "A", "sensoren": {"temperatur": TEMP, "temperatur_2": TEMP}, "konfiguration": {"liter": 0}})
    assert form["errors"] == {"sensoren": "gleicher_sensor"}
    await flow.async_step_user({"name": "A", "temperatur": TEMP, "temperatur_2": TEMP_2, "liter": 0})
    await flow.async_step_heizen({"steuerung": {"heizstab": HEIZ}, "konfiguration": {"heizstab_watt": 0}})
    form = await flow.async_step_kuehlen({"steuerung": {"kuehlung": HEIZ}, "konfiguration": {"kuehlung_watt": 0}})
    assert form["errors"] == {"steuerung": "gleiche_steckdose"}
    await flow.async_step_heizen({"heizstab": HEIZ, "heizstab_zaehler": HEIZ_ZAEHLER, "heizstab_watt": 0})
    form = await flow.async_step_beleuchtung({
        "steuerung": {"beleuchtung": HEIZ}, "sensoren": {"beleuchtung_zaehler": HEIZ_ZAEHLER},
        "konfiguration": {"beleuchtung_watt": 0, "licht_zeitquelle": "uhrzeit", "licht_versatz_an": 0, "licht_versatz_aus": 0},
    })
    assert form["errors"] == {"steuerung": "gleiche_steckdose", "sensoren": "gleicher_zaehler"}
    form = await flow.async_step_nachfuellen({"steuerung": {"nf_pumpe": NF_PUMPE}, "sensoren": {"nf_niedrig_bei": "an", "nf_hoch_bei": "an"}})
    assert form["errors"] == {"sensoren": "sensor_fehlt"}
    form = await flow.async_step_temperatur({"sensoren": {"temperatur": TEMP}, "konfiguration": {"plausibel_min": 20, "plausibel_max": 22}})
    assert form["errors"] == {"konfiguration": "bereich_ungueltig"}


async def test_steckdose_eines_anderen_aquariums() -> None:
    hass = aquarium()
    hass.config_entries.liste.append(ha_attrappe.ConfigEntry(hass, {"temperatur": TEMP, "filterpumpe": PUMPE}, entry_id="anderes"))
    flow = _optionen_flow(hass, {"temperatur": TEMP_2})
    form = await flow.async_step_filterpumpe({"steuerung": {"filterpumpe": PUMPE}, "konfiguration": {"filterpumpe_watt": 0}})
    assert form["errors"] == {"steuerung": "schon_verwendet"}


async def test_einstellungen_aendern_und_leeren() -> None:
    hass = aquarium()
    flow = _optionen_flow(hass, {"temperatur": TEMP, "heizstab": HEIZ, "kuehlung": KUEHL, "beleuchtung": LICHT})
    menue = await flow.async_step_init()
    assert menue["type"] == "menu" and menue["menu_options"][-1] == "speichern"
    assert menue["menu_options"][:-1] == list(config_flow.MENU_SEITEN)
    assert set(menue["menu_options"][:-1]) == set(SEITEN)
    # Kühlung entfernen (Feld geleert – der Abschnitt kommt ohne das Feld zurück)
    await flow.async_step_kuehlen({"steuerung": {}, "sensoren": {}, "konfiguration": {"kuehlung_watt": 0}})
    await flow.async_step_heizen({"steuerung": {"heizstab": HEIZ}, "konfiguration": {"heizstab_watt": 100}})
    await flow.async_step_nachfuellen({"steuerung": {"nf_pumpe": NF_PUMPE}, "sensoren": {"nf_sensor": NF_SENSOR, "nf_niedrig_bei": "aus", "nf_hoch_bei": "an"}})
    await flow.async_step_wartung({"konfiguration": {"filter_matten": 3, "wartung_pumpe_aus": True, "erinnerung_uhrzeit": "19:00:00", "vorwarnung_tage": 5}})
    ergebnis = await flow.async_step_speichern()
    daten = ergebnis["data"]
    assert "kuehlung" not in daten and daten["heizstab_watt"] == 100 and daten["beleuchtung"] == LICHT
    assert daten["nf_niedrig_bei"] == "aus"
    assert daten["filter_matten"] == 3 and daten["wartung_pumpe_aus"] is True and daten["erinnerung_uhrzeit"] == "19:00:00"


async def test_formulare_zeigen_aktuelle_werte() -> None:
    hass = aquarium()
    flow = _optionen_flow(hass, {"temperatur": TEMP, "heizstab": HEIZ, "leck_ausschalten": ["heizstab"], "benachrichtigen": ["notify.mobile_app_handy"]})
    for seite in SEITEN:
        form = await getattr(flow, f"async_step_{seite}")()
        assert form["type"] == "form" and form["step_id"] == seite
        felder = {str(feld) for feld in form["data_schema"].schema}
        if seite == "duenger":
            assert felder == {"kanal_1", "kanal_2", "kanal_3", "kanal_4"}
            continue
        abschnitte = _felder(form)
        assert set(abschnitte) == set(ABSCHNITTE[seite]), seite
        for abschnitt, namen in ABSCHNITTE[seite].items():
            assert abschnitte[abschnitt] == set(namen), (seite, abschnitt)
    form = await flow.async_step_heizen()
    marker = next(m for m in form["data_schema"].schema["steuerung"].schema.schema if str(m) == "heizstab")
    assert marker.description == {"suggested_value": HEIZ}


def test_jedes_feld_genau_einmal() -> None:
    from custom_components.pebs_aquarium.const import STANDARDWERTE  # noqa: PLC0415

    felder = [f for abschnitte in ABSCHNITTE.values() for teil in abschnitte.values() for f in teil]
    assert len(felder) == len(set(felder))
    assert set(STANDARDWERTE) - set(felder) <= {k for k in STANDARDWERTE if k.startswith("duenger_")}
