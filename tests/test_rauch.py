"""Rauchtest: lässt sich die Integration einrichten?"""

from conftest import GRUND_OPTIONEN, aquarium, einrichten


async def test_einrichten_minimal() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, {"temperatur": "sensor.aqua_wassertemperatur"})
    assert "sensor.aquarium_wassertemperatur" in hass.entitaeten
    assert hass.entitaeten["sensor.aquarium_wassertemperatur"].native_value == 25.0


async def test_einrichten_grund() -> None:
    hass = aquarium(25.0)
    await einrichten(hass, GRUND_OPTIONEN)
    assert "select.aquarium_heizstab_modus" in hass.entitaeten
