"""Gemeinsame Hilfen: Attrappen laden und ein Aquarium aufbauen."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import inspect
from pathlib import Path
import sys
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ha_attrappe  # noqa: E402

ha_attrappe.installieren()

TEMP = "sensor.aqua_wassertemperatur"
TEMP_2 = "sensor.aqua_wassertemperatur_2"
RAUM = "sensor.wohnzimmer_temperatur"
HEIZ = "switch.aqua_heizstab"
KUEHL = "switch.aqua_kuehlung"
LICHT = "switch.aqua_licht"
LAMPE = "light.aqua_sunriser"
PUMPE = "switch.aqua_pumpe"
STUFE = "number.aqua_pumpe_stufe"
STOERUNG = "binary_sensor.aqua_pumpe_blockiert"
CO2 = "switch.aqua_co2"
PH = "sensor.aqua_ph"
HEIZ_ZAEHLER = "sensor.aqua_heizstab_energie"
KUEHL_LEISTUNG = "sensor.aqua_kuehlung_leistung"
NF_PUMPE = "switch.aqua_nachfuellpumpe"
NF_SENSOR = "binary_sensor.aqua_wasserstand"
NF_HOCH = "binary_sensor.aqua_ueberlauf"
LECK = "binary_sensor.aqua_leck"
DUENGER_REST = "sensor.dosierpumpe_1_restmenge"
DUENGER_MENGE = "sensor.dosierpumpe_1_gesamt"
DUENGER_2_MENGE = "sensor.dosierpumpe_2_heute"
PREIS = "input_number.strompreis_bezug"
HANDY = "notify.mobile_app_handy"

GRUND_OPTIONEN: dict[str, Any] = {
    "temperatur": TEMP,
    "heizstab": HEIZ,
    "kuehlung": KUEHL,
    "benachrichtigen": [HANDY],
}


def ortszeit(tag: int, stunde: int, minute: int = 0, sekunde: int = 0) -> datetime:
    return datetime(2026, 11, tag, stunde, minute, sekunde, tzinfo=ha_attrappe.ZEITZONE)


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> bool | None:
    """Asynchrone Tests ohne Zusatzpaket ausführen."""
    if inspect.iscoroutinefunction(pyfuncitem.obj):
        argumente = {name: pyfuncitem.funcargs[name] for name in pyfuncitem._fixtureinfo.argnames}
        asyncio.run(pyfuncitem.obj(**argumente))
        return True
    return None


@pytest.fixture(autouse=True)
def _zuruecksetzen() -> None:
    ha_attrappe.Store.daten.clear()
    ha_attrappe.SONNE.clear()
    ha_attrappe.UHR.stellen(ortszeit(26, 12))


def aquarium(temperatur: float | str = 25.0) -> ha_attrappe.FakeHass:
    """Zustände eines Beispiel-Aquariums."""
    hass = ha_attrappe.FakeHass()
    s = hass.states.setzen
    s(TEMP, temperatur, {"device_class": "temperature", "unit_of_measurement": "°C", "friendly_name": "Wassertemperatur"})
    s(TEMP_2, temperatur, {"device_class": "temperature", "unit_of_measurement": "°C", "friendly_name": "Wassertemperatur 2"})
    s(RAUM, 21.0, {"device_class": "temperature", "unit_of_measurement": "°C", "friendly_name": "Wohnzimmer"})
    for eid, name in ((HEIZ, "Heizstab"), (KUEHL, "Lüfter"), (LICHT, "Licht"), (PUMPE, "Filterpumpe"), (CO2, "CO2"), (NF_PUMPE, "Nachfüllpumpe")):
        s(eid, "off", {"friendly_name": name})
    s(PUMPE, "on", {"friendly_name": "Filterpumpe"})
    s(LAMPE, "off", {"friendly_name": "Sunriser", "supported_features": 32})
    s(STUFE, 41, {"min": 30, "max": 100})
    s(STOERUNG, "off", {"friendly_name": "Motor blockiert"})
    s(PH, 7.0, {"friendly_name": "pH"})
    s(HEIZ_ZAEHLER, 10.0, {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"})
    s(KUEHL_LEISTUNG, 0.0, {"device_class": "power", "unit_of_measurement": "W"})
    s(NF_SENSOR, "off", {"friendly_name": "Wasserstand"})
    s(NF_HOCH, "off", {"friendly_name": "Überlauf"})
    s(LECK, "off", {"friendly_name": "Leckmelder", "device_class": "moisture"})
    s(DUENGER_REST, 500, {"unit_of_measurement": "mL"})
    s(DUENGER_MENGE, 100, {"unit_of_measurement": "mL", "state_class": "total_increasing"})
    s(DUENGER_2_MENGE, 0, {"unit_of_measurement": "mL", "state_class": "total"})
    s(PREIS, 0.3725, {"unit_of_measurement": "€/kWh"})
    return hass


async def laufen_lassen(runden: int = 30) -> None:
    for _ in range(runden):
        await asyncio.sleep(0)


async def einrichten(
    hass: ha_attrappe.FakeHass,
    optionen: dict[str, Any] | None = None,
    gespeichert: dict[str, Any] | None = None,
    *,
    starten: bool = True,
) -> ha_attrappe.ConfigEntry:
    """Integration wie Home Assistant einrichten und starten."""
    from custom_components import pebs_aquarium  # noqa: PLC0415

    if gespeichert is not None:
        ha_attrappe.Store.daten["pebs_aquarium.eintrag1"] = gespeichert
    entry = ha_attrappe.ConfigEntry(hass, dict(optionen if optionen is not None else GRUND_OPTIONEN))
    hass.config_entries.liste.append(entry)
    assert await pebs_aquarium.async_setup_entry(hass, entry) is True
    await laufen_lassen()
    if starten:
        await ha_gestartet(hass)
    return entry


async def ha_gestartet(hass: ha_attrappe.FakeHass) -> None:
    for rueckruf in list(hass.gestartet):
        rueckruf(hass)
    hass.gestartet.clear()
    await laufen_lassen()


async def warten(hass: ha_attrappe.FakeHass, **dauer: float) -> None:
    """Uhr minutenweise vorstellen, Takt und Timer auslösen."""
    ende = ha_attrappe.UHR.jetzt + timedelta(**dauer)
    while ha_attrappe.UHR.jetzt < ende:
        schritt = min(timedelta(minutes=1), ende - ha_attrappe.UHR.jetzt)
        ziel = ha_attrappe.UHR.jetzt + schritt
        # Timer, die vor dem nächsten Takt fällig werden, zu ihrer Zeit auslösen – auch neu geplante
        for _ in range(1000):
            faellig = [t for t in hass.timer if t.faellig <= ziel.astimezone(ha_attrappe.UTC)]
            if not faellig:
                break
            erster = min(faellig, key=lambda t: t.faellig)
            ha_attrappe.UHR.stellen(max(ha_attrappe.UHR.jetzt, erster.faellig.astimezone(ha_attrappe.ZEITZONE)))
            hass.timer_ausloesen()
            await laufen_lassen()
        ha_attrappe.UHR.stellen(ziel)
        if schritt == timedelta(minutes=1):
            hass.minute()
        await laufen_lassen()


async def setzen(hass: ha_attrappe.FakeHass, entity_id: str, wert: Any, attribute: dict[str, Any] | None = None) -> None:
    hass.states.setzen(entity_id, wert, attribute)
    await laufen_lassen()


def entitaet(hass: ha_attrappe.FakeHass, entity_id: str) -> Any:
    return hass.entitaeten[entity_id]


def zustand(hass: ha_attrappe.FakeHass, entity_id: str) -> Any:
    """Wert einer Entität der Integration (Sensor, Schalter …)."""
    e = hass.entitaeten[entity_id]
    for attribut in ("native_value", "is_on", "current_option"):
        if hasattr(e, attribut):
            return getattr(e, attribut)
    raise AttributeError(entity_id)


def meldungen(hass: ha_attrappe.FakeHass) -> list[str]:
    return [f"{d.get('title')}: {d.get('message')}" for d in hass.services.gefiltert("notify")]


def logbuch(hass: ha_attrappe.FakeHass) -> list[str]:
    return [d["message"] for d in hass.services.gefiltert("logbook", "log")]
