"""Auswahl der Betriebsart von Heizstab und Kühlung."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity

from .const import HEIZSTAB, KUEHLUNG
from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung
from .temperatur import Modus

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Auswahlen anlegen (nur für eingerichtete Geräte)."""
    st = entry.runtime_data
    entitaeten = []
    if st.temperatur.heizstab:
        entitaeten.append(ModusAuswahl(st, HEIZSTAB))
    if st.temperatur.kuehlung:
        entitaeten.append(ModusAuswahl(st, KUEHLUNG))
    async_add_entities(entitaeten)


class ModusAuswahl(AquariumEntitaet, SelectEntity):
    """Automatik, Ein oder Aus."""

    _attr_options = [modus.value for modus in Modus]

    def __init__(self, st: AquariumSteuerung, geraet: str) -> None:
        """Auswahl für ein Gerät."""
        super().__init__(st, "select", f"{geraet}_modus")
        self._geraet = geraet

    @property
    def current_option(self) -> str:
        """Gewählte Betriebsart."""
        return self._st.temperatur.modus[self._geraet].value

    async def async_select_option(self, option: str) -> None:
        """Betriebsart setzen."""
        await self._st.temperatur.async_modus_setzen(self._geraet, Modus(option))
