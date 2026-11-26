"""Datum der letzten Filterreinigung (nachträglich eintragbar)."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from homeassistant.components.date import DateEntity

from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Datum anlegen."""
    async_add_entities([FilterDatum(entry.runtime_data)])


class FilterDatum(AquariumEntitaet, DateEntity):
    """Wann der Filter zuletzt gereinigt wurde."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Datum anlegen."""
        super().__init__(st, "date", "filter_zuletzt_gereinigt", gruppe="filter")

    @property
    def native_value(self) -> date | None:
        """Letzte Reinigung."""
        return self._st.pumpe.filter_zuletzt

    async def async_set_value(self, value: date) -> None:
        """Datum eintragen."""
        await self._st.pumpe.async_filter_gereinigt(value)
