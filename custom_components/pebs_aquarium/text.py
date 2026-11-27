"""Licht- und CO2-Pläne als Text: beliebig viele Ein-/Aus-Zeiten je Tag, getrennt für Werktag und Wochenende."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.const import EntityCategory

from .const import P_CO2_WERKTAG, P_CO2_WOCHENENDE, P_LICHT_WERKTAG, P_LICHT_WOCHENENDE
from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0

LICHT_PLAENE = (P_LICHT_WERKTAG, P_LICHT_WOCHENENDE)
CO2_PLAENE = (P_CO2_WERKTAG, P_CO2_WOCHENENDE)


def schluessel_fuer(st: AquariumSteuerung) -> list[str]:
    """Pläne, die es bei diesen Einstellungen gibt."""
    liste: list[str] = []
    if st.licht.licht_vorhanden or (st.licht.co2 is not None and st.licht.co2_nach_licht):
        liste += LICHT_PLAENE
    if st.licht.co2 is not None and not st.licht.co2_nach_licht:
        liste += CO2_PLAENE
    return liste


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Plan-Felder anlegen."""
    st = entry.runtime_data
    async_add_entities([PlanText(st, schluessel) for schluessel in schluessel_fuer(st)])


class PlanText(AquariumEntitaet, TextEntity):
    """„06:00–13:00, 15:00–23:30“ – SA/SU für Sonnenauf- und -untergang, leer = aus."""

    _attr_mode = TextMode.TEXT
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_max = 255

    def __init__(self, st: AquariumSteuerung, schluessel: str) -> None:
        """Plan anlegen."""
        super().__init__(st, "text", schluessel)
        self.gruppe = "plaene"

    @property
    def native_value(self) -> str:
        """Gespeicherter Plan."""
        return self._st.plaene[self._schluessel]

    async def async_set_value(self, value: str) -> None:
        """Plan prüfen und übernehmen."""
        await self._st.async_plan_setzen(self._schluessel, value)
