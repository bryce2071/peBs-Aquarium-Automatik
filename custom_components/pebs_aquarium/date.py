"""Datum der letzten Filterreinigung (nachträglich eintragbar) – bei mehreren Filtermatten je Matte."""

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


def schluessel_fuer(st: AquariumSteuerung) -> list[str]:
    """Datums-Entitäten, die es bei diesen Einstellungen gibt."""
    if st.pumpe.matten:
        return [f"filtermatte_{n}_gereinigt" for n in st.pumpe.matten]
    return ["filter_zuletzt_gereinigt"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Datum anlegen."""
    st = entry.runtime_data
    if st.pumpe.matten:
        async_add_entities([FilterMatteDatum(st, n) for n in st.pumpe.matten])
    else:
        async_add_entities([FilterDatum(st)])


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


class FilterMatteDatum(AquariumEntitaet, DateEntity):
    """Wann eine Filtermatte zuletzt gereinigt wurde."""

    def __init__(self, st: AquariumSteuerung, nummer: int) -> None:
        """Datum der Matte anlegen."""
        super().__init__(
            st, "date", f"filtermatte_{nummer}_gereinigt", gruppe="filter",
            uebersetzung="filtermatte_gereinigt", platzhalter={"nummer": str(nummer)},
        )
        self._nummer = nummer

    @property
    def native_value(self) -> date | None:
        """Letzte Reinigung dieser Matte."""
        return self._st.pumpe.matten.get(self._nummer)

    async def async_set_value(self, value: date) -> None:
        """Datum für diese Matte eintragen."""
        await self._st.pumpe.async_filter_gereinigt(value, self._nummer)
