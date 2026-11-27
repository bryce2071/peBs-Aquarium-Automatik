"""peBs Aquarium-Automatik.

Regelt Heizstab und Kühlung (ohne dass sie sich in die Quere kommen), prüft die
Wassertemperatur auf Plausibilität, schaltet bei Sensorausfall sicher ab, zählt
Strom und Kosten, plant Licht und CO2, überwacht Filterpumpe, Filterreinigung,
Dünger, Nachfüllung, Leckage und die Erreichbarkeit aller beteiligten Geräte.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .config_flow import NEU_LADEN_EINGEBAUT
from .steuerung import AquariumConfigEntry, AquariumSteuerung

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.DATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]


async def async_setup_entry(hass: HomeAssistant, entry: AquariumConfigEntry) -> bool:
    """Aquarium einrichten."""
    steuerung = AquariumSteuerung(hass, entry)
    await steuerung.async_laden()
    entry.runtime_data = steuerung
    steuerung.hauptgeraet_anlegen()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    steuerung.registry_aufraeumen()
    steuerung.untergeraete_einrichten()
    steuerung.async_starten()
    if not NEU_LADEN_EINGEBAUT:
        # Ältere Home-Assistant-Versionen laden nach geänderten Optionen nicht selbst neu.
        entry.async_on_unload(entry.add_update_listener(_async_optionen_geaendert))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AquariumConfigEntry) -> bool:
    """Aquarium entladen."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_stoppen()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: AquariumConfigEntry) -> None:
    """Gespeicherten Zustand löschen, wenn das Aquarium entfernt wird."""
    from homeassistant.helpers.storage import Store  # noqa: PLC0415

    from .const import DOMAIN, SPEICHER_VERSION  # noqa: PLC0415

    await Store(hass, SPEICHER_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()


async def _async_optionen_geaendert(hass: HomeAssistant, entry: AquariumConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
