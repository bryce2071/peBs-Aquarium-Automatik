"""Uhrzeiten der Licht- und CO2-Planung (Werktag und Wochenende)."""

from __future__ import annotations

from datetime import time
from typing import TYPE_CHECKING

from homeassistant.components.time import TimeEntity
from homeassistant.const import EntityCategory

from .const import (
    Z_CO2_AN_WERKTAG,
    Z_CO2_AN_WOCHENENDE,
    Z_CO2_AUS_WERKTAG,
    Z_CO2_AUS_WOCHENENDE,
    Z_CO2_PAUSE_BIS,
    Z_CO2_PAUSE_VON,
    Z_LICHT_AN_WERKTAG,
    Z_LICHT_AN_WOCHENENDE,
    Z_LICHT_AUS_WERKTAG,
    Z_LICHT_AUS_WOCHENENDE,
    Z_LICHT_PAUSE_BIS,
    Z_LICHT_PAUSE_VON,
)
from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0

LICHT_ZEITEN = (Z_LICHT_AN_WERKTAG, Z_LICHT_AUS_WERKTAG, Z_LICHT_AN_WOCHENENDE, Z_LICHT_AUS_WOCHENENDE)
CO2_ZEITEN = (Z_CO2_AN_WERKTAG, Z_CO2_AUS_WERKTAG, Z_CO2_AN_WOCHENENDE, Z_CO2_AUS_WOCHENENDE)
LICHT_PAUSE = (Z_LICHT_PAUSE_VON, Z_LICHT_PAUSE_BIS)
CO2_PAUSE = (Z_CO2_PAUSE_VON, Z_CO2_PAUSE_BIS)


def schluessel_fuer(st: AquariumSteuerung) -> list[str]:
    """Uhrzeiten, die es bei diesen Einstellungen gibt."""
    liste: list[str] = []
    licht_plan = st.licht.licht_vorhanden or (st.licht.co2 is not None and st.licht.co2_nach_licht)
    if licht_plan and not st.licht.sonne:
        liste += LICHT_ZEITEN
    if licht_plan:
        liste += LICHT_PAUSE
    if st.licht.co2 is not None and not st.licht.co2_nach_licht:
        liste += CO2_ZEITEN + CO2_PAUSE
    return liste


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Uhrzeiten anlegen."""
    st = entry.runtime_data
    async_add_entities([PlanZeit(st, schluessel) for schluessel in schluessel_fuer(st)])


class PlanZeit(AquariumEntitaet, TimeEntity):
    """Ein- oder Ausschaltzeit."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, st: AquariumSteuerung, schluessel: str) -> None:
        """Uhrzeit anlegen."""
        super().__init__(st, "time", schluessel, gruppe="einstellungen")

    @property
    def native_value(self) -> time:
        """Gespeicherte Uhrzeit."""
        return self._st.zeit(self._schluessel)

    async def async_set_value(self, value: time) -> None:
        """Uhrzeit setzen."""
        await self._st.async_zeit_setzen(self._schluessel, value)
