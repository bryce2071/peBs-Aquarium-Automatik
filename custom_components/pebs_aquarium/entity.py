"""Gemeinsame Basis der Entitäten."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.entity import Entity

from .bereiche import HAUPTENTITAETEN, bereich_fuer
from .steuerung import AquariumSteuerung


class AquariumEntitaet(Entity):
    """Entität, die ihren Zustand aus der Steuerung liest."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    gruppe = "temperatur"

    def __init__(
        self,
        st: AquariumSteuerung,
        plattform: str,
        schluessel: str,
        *,
        gruppe: str | None = None,
        uebersetzung: str | None = None,
        platzhalter: dict[str, str] | None = None,
    ) -> None:
        """Entität einem Aquarium zuordnen; Entitäts-ID mit deutschem Namen vorschlagen."""
        self._st = st
        self._schluessel = schluessel
        if gruppe:
            self.gruppe = gruppe
        self._attr_unique_id = f"{st.entry.entry_id}_{schluessel}"
        self._attr_translation_key = uebersetzung or schluessel
        if platzhalter:
            self._attr_translation_placeholders = platzhalter
        #: Untergerät (Temperatur, Heizen, Beleuchtung …) – dort nach Steuerung, Sensoren, Konfiguration geordnet
        self.bereich = bereich_fuer(schluessel)
        self._attr_device_info = st.geraet_info(self.bereich)
        if (plattform, schluessel) in HAUPTENTITAETEN:
            # Stellt das Untergerät selbst dar: Name = Gerätename (z. B. „Aquarium Beleuchtung“)
            self._attr_name = None
        self.entity_id = f"{plattform}.{st.praefix}_{schluessel}"
        st.unique_ids.add(self._attr_unique_id)

    async def async_added_to_hass(self) -> None:
        """Bei Änderungen der Gruppe neu schreiben."""
        await super().async_added_to_hass()
        self.async_on_remove(self._st.zuhoerer_hinzufuegen(self.gruppe, self.async_write_ha_state))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Standard: keine Zusatzinfos."""
        return None
