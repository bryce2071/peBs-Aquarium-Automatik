"""Tasten: Filter gereinigt, Nachfüllen, Leckalarm quittieren, Dünger aufgefüllt."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription

from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AquariumTasteBeschreibung(ButtonEntityDescription):
    """Was eine Taste tut."""

    druecken: Callable[[AquariumSteuerung], Awaitable[None]]
    vorhanden: Callable[[AquariumSteuerung], bool] = lambda st: True
    gruppe: str = "filter"
    uebersetzung: str | None = None
    platzhalter: dict[str, str] | None = None


def _feste() -> list[AquariumTasteBeschreibung]:
    return [
        AquariumTasteBeschreibung(
            key="filter_gereinigt",
            druecken=lambda st: st.pumpe.async_filter_gereinigt(),
        ),
        AquariumTasteBeschreibung(
            key="wasserwechsel_speichern",
            gruppe="wasserwechsel",
            druecken=lambda st: st.wasserwechsel.async_speichern(),
        ),
        AquariumTasteBeschreibung(
            key="wasserwechsel_loeschen",
            gruppe="wasserwechsel",
            druecken=lambda st: st.wasserwechsel.async_loeschen(),
        ),
        AquariumTasteBeschreibung(
            key="nachfuellen_jetzt",
            gruppe="nachfuellen",
            druecken=lambda st: st.nachfuellen.async_jetzt_nachfuellen(),
            vorhanden=lambda st: st.nachfuellen.vorhanden,
        ),
        AquariumTasteBeschreibung(
            key="nachfuellen_entsperren",
            gruppe="nachfuellen",
            druecken=lambda st: st.nachfuellen.async_entsperren(),
            vorhanden=lambda st: st.nachfuellen.vorhanden,
        ),
        AquariumTasteBeschreibung(
            key="nachfuellen_vorrat_aufgefuellt",
            gruppe="nachfuellen",
            druecken=lambda st: st.nachfuellen.async_vorrat_aufgefuellt(),
            vorhanden=lambda st: st.nachfuellen.vorhanden and st.nachfuellen.vorrat_gesamt > 0,
        ),
        AquariumTasteBeschreibung(
            key="leckage_quittieren",
            gruppe="nachfuellen",
            druecken=lambda st: st.nachfuellen.async_leck_quittieren(),
            vorhanden=lambda st: st.nachfuellen.leck_vorhanden,
        ),
    ]


def _duenger(st: AquariumSteuerung) -> list[AquariumTasteBeschreibung]:
    return [
        AquariumTasteBeschreibung(
            key=f"duenger_{nummer}_aufgefuellt",
            uebersetzung="duenger_aufgefuellt",
            platzhalter={"name": k.name},
            gruppe="duenger",
            druecken=lambda s, n=nummer: s.duenger.async_aufgefuellt(n),
            vorhanden=lambda s, n=nummer: s.duenger.kanaele[n].berechnet,
        )
        for nummer, k in st.duenger.kanaele.items()
    ]


def beschreibungen(st: AquariumSteuerung) -> list[AquariumTasteBeschreibung]:
    """Alle Tasten, die es bei diesen Einstellungen gibt."""
    return [b for b in (*_feste(), *_duenger(st)) if b.vorhanden(st)]


def alle_schluessel() -> set[str]:
    """Übersetzungsschlüssel aller möglichen Tasten."""
    return {b.key for b in _feste()} | {"duenger_aufgefuellt"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Tasten anlegen."""
    st = entry.runtime_data
    async_add_entities([AquariumTaste(st, b) for b in beschreibungen(st)])


class AquariumTaste(AquariumEntitaet, ButtonEntity):
    """Taste nach Beschreibung."""

    entity_description: AquariumTasteBeschreibung

    def __init__(self, st: AquariumSteuerung, beschreibung: AquariumTasteBeschreibung) -> None:
        """Taste anlegen."""
        super().__init__(
            st, "button", beschreibung.key,
            gruppe=beschreibung.gruppe,
            uebersetzung=beschreibung.uebersetzung,
            platzhalter=beschreibung.platzhalter,
        )
        self.entity_description = beschreibung

    async def async_press(self) -> None:
        """Gedrückt."""
        await self.entity_description.druecken(self._st)
