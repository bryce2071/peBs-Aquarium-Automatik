"""Schalter: Wartung, Fütterungspause, Automatiken und Geräte von Hand."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory

from .const import S_CO2_AUTOMATIK, S_LICHT_GLEICH, S_LICHTAUTOMATIK, S_NACHFUELLAUTOMATIK
from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AquariumSchalterBeschreibung(SwitchEntityDescription):
    """Woher ein Schalter seinen Zustand nimmt und was er tut."""

    wert: Callable[[AquariumSteuerung], bool | None]
    setzen: Callable[[AquariumSteuerung, bool], Awaitable[None]]
    attribute: Callable[[AquariumSteuerung], dict[str, Any]] | None = None
    vorhanden: Callable[[AquariumSteuerung], bool] = lambda st: True
    gruppe: str = "temperatur"


def _bis(zeitpunkt: Any) -> dict[str, Any]:
    return {"endet_um": zeitpunkt.isoformat() if zeitpunkt else None}


BESCHREIBUNGEN: tuple[AquariumSchalterBeschreibung, ...] = (
    AquariumSchalterBeschreibung(
        key="wartung",
        wert=lambda st: st.temperatur.wartung_aktiv,
        setzen=lambda st, an: st.temperatur.async_wartung(an),
        attribute=lambda st: _bis(st.temperatur.wartung_bis if st.temperatur.wartung_aktiv else None),
    ),
    AquariumSchalterBeschreibung(
        key="futterpause",
        gruppe="pumpe",
        wert=lambda st: st.pumpe.futterpause_aktiv,
        setzen=lambda st, an: st.pumpe.async_futterpause(an),
        attribute=lambda st: _bis(st.pumpe.futterpause_bis if st.pumpe.futterpause_aktiv else None),
        vorhanden=lambda st: st.pumpe.futterpause_moeglich,
    ),
    AquariumSchalterBeschreibung(
        key="filterpumpe",
        gruppe="pumpe",
        wert=lambda st: st.ist_an(st.pumpe.pumpe),
        setzen=lambda st, an: st.pumpe.async_pumpe_schalten(an),
        vorhanden=lambda st: st.pumpe.pumpe is not None,
    ),
    AquariumSchalterBeschreibung(
        key="beleuchtung",
        gruppe="licht",
        wert=lambda st: st.licht.licht_an,
        setzen=lambda st, an: st.licht.async_licht_schalten(an),
        vorhanden=lambda st: st.licht.licht_vorhanden,
    ),
    AquariumSchalterBeschreibung(
        key="co2",
        gruppe="licht",
        wert=lambda st: st.ist_an(st.licht.co2),
        setzen=lambda st, an: st.licht.async_co2_schalten(an),
        vorhanden=lambda st: st.licht.co2 is not None,
    ),
    AquariumSchalterBeschreibung(
        key=S_LICHTAUTOMATIK,
        gruppe="licht",
        wert=lambda st: st.schalter[S_LICHTAUTOMATIK],
        setzen=lambda st, an: st.async_schalter_setzen(S_LICHTAUTOMATIK, an),
        vorhanden=lambda st: st.licht.licht_vorhanden,
    ),
    AquariumSchalterBeschreibung(
        # An: alle dimmbaren Lampen mit der gemeinsamen „Helligkeit“; aus: eigene Helligkeit je Lampe
        key=S_LICHT_GLEICH,
        gruppe="licht",
        entity_category=EntityCategory.CONFIG,
        wert=lambda st: st.schalter[S_LICHT_GLEICH],
        setzen=lambda st, an: st.async_schalter_setzen(S_LICHT_GLEICH, an),
        vorhanden=lambda st: len(st.licht.dimmbar) > 1,
    ),
    AquariumSchalterBeschreibung(
        key=S_CO2_AUTOMATIK,
        gruppe="licht",
        wert=lambda st: st.schalter[S_CO2_AUTOMATIK],
        setzen=lambda st, an: st.async_schalter_setzen(S_CO2_AUTOMATIK, an),
        vorhanden=lambda st: st.licht.co2 is not None,
    ),
    AquariumSchalterBeschreibung(
        key=S_NACHFUELLAUTOMATIK,
        gruppe="nachfuellen",
        wert=lambda st: st.schalter[S_NACHFUELLAUTOMATIK],
        setzen=lambda st, an: st.async_schalter_setzen(S_NACHFUELLAUTOMATIK, an),
        vorhanden=lambda st: st.nachfuellen.vorhanden,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Schalter anlegen."""
    st = entry.runtime_data
    async_add_entities([AquariumSchalter(st, b) for b in BESCHREIBUNGEN if b.vorhanden(st)])


class AquariumSchalter(AquariumEntitaet, SwitchEntity):
    """Schalter nach Beschreibung."""

    entity_description: AquariumSchalterBeschreibung

    def __init__(self, st: AquariumSteuerung, beschreibung: AquariumSchalterBeschreibung) -> None:
        """Schalter anlegen."""
        super().__init__(st, "switch", beschreibung.key, gruppe=beschreibung.gruppe)
        self.entity_description = beschreibung

    @property
    def is_on(self) -> bool | None:
        """Zustand."""
        return self.entity_description.wert(self._st)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Zusatzinfos."""
        if self.entity_description.attribute is None:
            return None
        return self.entity_description.attribute(self._st)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Einschalten."""
        await self.entity_description.setzen(self._st, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Ausschalten."""
        await self.entity_description.setzen(self._st, False)
