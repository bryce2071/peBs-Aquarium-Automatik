"""Daten: letzte Filterreinigung (je Filtermatte) und das Datum im Wasserwechsel-Formular."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from homeassistant.components.date import DateEntity
from homeassistant.const import EntityCategory

from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0


def schluessel_fuer(st: AquariumSteuerung) -> list[str]:
    """Datums-Entitäten, die es bei diesen Einstellungen gibt."""
    if st.pumpe.matten:
        return ["wasserwechsel_datum", *(f"filtermatte_{n}_gereinigt" for n in st.pumpe.matten)]
    return ["wasserwechsel_datum", "filter_zuletzt_gereinigt"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Datum anlegen."""
    st = entry.runtime_data
    entitaeten: list[DateEntity] = [WasserwechselDatum(st)]
    if st.pumpe.matten:
        entitaeten += [FilterMatteDatum(st, n) for n in st.pumpe.matten]
    else:
        entitaeten.append(FilterDatum(st))
    async_add_entities(entitaeten)


class FilterDatum(AquariumEntitaet, DateEntity):
    """Wann der Filter zuletzt gereinigt wurde."""

    _attr_entity_category = EntityCategory.CONFIG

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

    _attr_entity_category = EntityCategory.CONFIG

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


class WasserwechselDatum(AquariumEntitaet, DateEntity):
    """Formular Wasserwechsel: Datum (Standard heute)."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Datum anlegen."""
        super().__init__(st, "date", "wasserwechsel_datum", gruppe="wasserwechsel")

    @property
    def native_value(self) -> date:
        """Datum im Formular."""
        return self._st.wasserwechsel.formular_datum()

    async def async_set_value(self, value: date) -> None:
        """Datum ins Formular übernehmen (gespeichert wird mit der Taste)."""
        await self._st.wasserwechsel.async_datum(value)
