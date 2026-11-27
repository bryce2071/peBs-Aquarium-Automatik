"""Einstellbare Zahlen: Temperaturgrenzen, Strompreis, Dauern, Licht, CO2, pH."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import EntityCategory

from .const import (
    E_CO2_FRUEHER_AUS,
    E_CO2_VORLAUF,
    E_FILTER_INTERVALL,
    E_FILTER_INTERVALL_MONATE,
    E_FUTTERPAUSE_DAUER,
    E_HYST_HEIZEN,
    E_HYST_KUEHLEN,
    E_LICHT_AUFGANG,
    E_LICHT_DIMMZEIT,
    E_LICHT_HAND_DAUER,
    E_LICHT_HAND_HELLIGKEIT,
    E_LICHT_HELLIGKEIT,
    E_LICHT_UNTERGANG,
    E_MAX,
    E_MIN,
    E_PH_ALARM,
    E_PH_HYSTERESE,
    E_PH_ZIEL,
    E_STROMPREIS,
    E_WARTUNG_DAUER,
    E_WW_INTERVALL,
    E_WW_PROZENT,
)
from homeassistant.helpers import entity_registry as er

from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung
from .sunriser import kanal_nummer

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0

#: Übersetzung der eigenen Helligkeit je Lampe („Helligkeit {lampe}“)
LAMPEN_SCHLUESSEL = "licht_helligkeit_lampe"


@dataclass(frozen=True, kw_only=True)
class AquariumZahlBeschreibung(NumberEntityDescription):
    """Einstellung mit Grenzen."""

    vorhanden: Callable[[AquariumSteuerung], bool] = lambda st: True
    gruppe: str = "temperatur"


BESCHREIBUNGEN: tuple[AquariumZahlBeschreibung, ...] = (
    AquariumZahlBeschreibung(
        key=E_MIN, native_min_value=10, native_max_value=35, native_step=0.1,
        native_unit_of_measurement="°C", mode=NumberMode.BOX,
    ),
    AquariumZahlBeschreibung(
        key=E_MAX, native_min_value=10, native_max_value=35, native_step=0.1,
        native_unit_of_measurement="°C", mode=NumberMode.BOX,
    ),
    AquariumZahlBeschreibung(
        key=E_HYST_HEIZEN, native_min_value=0.1, native_max_value=3, native_step=0.1,
        native_unit_of_measurement="K", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        vorhanden=lambda st: st.temperatur.heizstab is not None,
    ),
    AquariumZahlBeschreibung(
        key=E_HYST_KUEHLEN, native_min_value=0.1, native_max_value=3, native_step=0.1,
        native_unit_of_measurement="K", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        vorhanden=lambda st: st.temperatur.kuehlung is not None,
    ),
    AquariumZahlBeschreibung(
        key=E_STROMPREIS, native_min_value=0, native_max_value=2, native_step=0.0001,
        native_unit_of_measurement="EUR/kWh", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="energie", vorhanden=lambda st: st.energie.vorhanden,
    ),
    AquariumZahlBeschreibung(
        key=E_WARTUNG_DAUER, native_min_value=5, native_max_value=480, native_step=5,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
    ),
    AquariumZahlBeschreibung(
        key=E_FUTTERPAUSE_DAUER, native_min_value=1, native_max_value=60, native_step=1,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="pumpe", vorhanden=lambda st: st.pumpe.futterpause_moeglich,
    ),
    AquariumZahlBeschreibung(
        key=E_FILTER_INTERVALL, native_min_value=1, native_max_value=365, native_step=1,
        native_unit_of_measurement="d", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="filter", vorhanden=lambda st: not st.pumpe.in_monaten,
    ),
    AquariumZahlBeschreibung(
        # Filterbecken und Mattenfilter: lange Standzeit, Zyklus in Monaten (Einheit steht im Namen)
        key=E_FILTER_INTERVALL_MONATE, native_min_value=1, native_max_value=48, native_step=1,
        mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="filter", vorhanden=lambda st: st.pumpe.in_monaten,
    ),
    AquariumZahlBeschreibung(
        # Formularfeld Wasserwechsel (Menge in Prozent)
        key=E_WW_PROZENT, native_min_value=1, native_max_value=100, native_step=1,
        native_unit_of_measurement="%", mode=NumberMode.BOX, gruppe="wasserwechsel",
    ),
    AquariumZahlBeschreibung(
        key=E_WW_INTERVALL, native_min_value=0, native_max_value=90, native_step=1,
        native_unit_of_measurement="d", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="wasserwechsel",
    ),
    AquariumZahlBeschreibung(
        key=E_LICHT_HELLIGKEIT, native_min_value=1, native_max_value=100, native_step=1,
        native_unit_of_measurement="%", mode=NumberMode.SLIDER, gruppe="licht",
        vorhanden=lambda st: bool(st.licht.dimmbar),
    ),
    AquariumZahlBeschreibung(
        key=E_LICHT_AUFGANG, native_min_value=0, native_max_value=240, native_step=5,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="licht", vorhanden=lambda st: bool(st.licht.dimmbar),
    ),
    AquariumZahlBeschreibung(
        key=E_LICHT_UNTERGANG, native_min_value=0, native_max_value=240, native_step=5,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="licht", vorhanden=lambda st: bool(st.licht.dimmbar),
    ),
    AquariumZahlBeschreibung(
        # Dimmzeit für alle Schaltpunkte zwischen dem ersten Ein- und dem letzten Ausschalten
        key=E_LICHT_DIMMZEIT, native_min_value=1, native_max_value=60, native_step=1,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="licht", vorhanden=lambda st: bool(st.licht.dimmbar),
    ),
    AquariumZahlBeschreibung(
        key=E_LICHT_HAND_HELLIGKEIT, native_min_value=1, native_max_value=100, native_step=1,
        native_unit_of_measurement="%", mode=NumberMode.BOX, gruppe="licht",
        vorhanden=lambda st: bool(st.licht.dimmbar),
    ),
    AquariumZahlBeschreibung(
        # Von Hand eingeschaltet außerhalb der Lichtzeiten: nach so vielen Minuten zurück zum Plan (0 = erst beim nächsten Schaltpunkt)
        key=E_LICHT_HAND_DAUER, native_min_value=0, native_max_value=720, native_step=5,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="licht", vorhanden=lambda st: st.licht.licht_vorhanden,
    ),
    AquariumZahlBeschreibung(
        key=E_CO2_VORLAUF, native_min_value=0, native_max_value=240, native_step=5,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="licht", vorhanden=lambda st: st.licht.co2 is not None and st.licht.co2_nach_licht,
    ),
    AquariumZahlBeschreibung(
        key=E_CO2_FRUEHER_AUS, native_min_value=0, native_max_value=240, native_step=5,
        native_unit_of_measurement="min", mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG,
        gruppe="licht", vorhanden=lambda st: st.licht.co2 is not None and st.licht.co2_nach_licht,
    ),
    AquariumZahlBeschreibung(
        key=E_PH_ZIEL, native_min_value=5.5, native_max_value=8.5, native_step=0.05,
        mode=NumberMode.BOX, gruppe="licht",
        vorhanden=lambda st: st.licht.co2 is not None and st.licht.ph_sensor is not None,
    ),
    AquariumZahlBeschreibung(
        key=E_PH_HYSTERESE, native_min_value=0.02, native_max_value=1, native_step=0.01,
        mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG, gruppe="licht",
        vorhanden=lambda st: st.licht.co2 is not None and st.licht.ph_sensor is not None,
    ),
    AquariumZahlBeschreibung(
        key=E_PH_ALARM, native_min_value=4, native_max_value=8, native_step=0.05,
        mode=NumberMode.BOX, entity_category=EntityCategory.CONFIG, gruppe="licht",
        vorhanden=lambda st: st.licht.co2 is not None and st.licht.ph_sensor is not None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Zahlen anlegen."""
    st = entry.runtime_data
    entitaeten: list[NumberEntity] = [AquariumZahl(st, b) for b in BESCHREIBUNGEN if b.vorhanden(st)]
    if len(st.licht.dimmbar) > 1:
        entitaeten.extend(LampenHelligkeit(st, lampe) for lampe in st.licht.dimmbar)
    async_add_entities(entitaeten)


def lampen_bezeichnung(st: AquariumSteuerung, lampe: str) -> tuple[str, str]:
    """Schlüssel-Endung und Name einer Lampe: Sunriser-Kanäle als „Kanal 3“, sonst ihr Name."""
    pwm = kanal_nummer(st.hass, lampe)
    if pwm is not None:
        return f"kanal_{pwm}", st.t("kanal", nummer=pwm)
    eintrag = er.async_get(st.hass).async_get(lampe)
    name = (eintrag.name or eintrag.original_name) if eintrag is not None else None
    return lampe.split(".", 1)[-1], str(name or st.name(lampe))


class AquariumZahl(AquariumEntitaet, NumberEntity):
    """Einstellung, die in der Steuerung gespeichert wird."""

    entity_description: AquariumZahlBeschreibung

    def __init__(self, st: AquariumSteuerung, beschreibung: AquariumZahlBeschreibung) -> None:
        """Zahl anlegen."""
        super().__init__(st, "number", beschreibung.key, gruppe=beschreibung.gruppe)
        self.entity_description = beschreibung
        self.gruppe = "einstellungen"

    @property
    def native_value(self) -> float:
        """Aktueller Wert."""
        return self._st.einstellungen[self.entity_description.key]

    async def async_set_native_value(self, value: float) -> None:
        """Wert setzen (Grenzen werden geprüft)."""
        await self._st.async_einstellung_setzen(self.entity_description.key, value)


class LampenHelligkeit(AquariumEntitaet, NumberEntity):
    """Eigene Helligkeit einer Lampe im Plan – gilt, wenn „Alle Lampen gleich hell“ aus ist."""

    _attr_native_min_value = 1
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = "%"
    _attr_mode = NumberMode.SLIDER
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, st: AquariumSteuerung, lampe: str) -> None:
        """Zahl für eine Lampe anlegen."""
        endung, name = lampen_bezeichnung(st, lampe)
        super().__init__(
            st, "number", f"licht_helligkeit_{endung}", gruppe="einstellungen",
            uebersetzung=LAMPEN_SCHLUESSEL, platzhalter={"lampe": name},
        )
        self._lampe = lampe

    @property
    def native_value(self) -> float:
        """Eingestellte Helligkeit der Lampe."""
        return self._st.licht.lampe_helligkeit_anzeige(self._lampe)

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Welche Lampe."""
        return {"lampe": self._lampe}

    async def async_set_native_value(self, value: float) -> None:
        """Helligkeit der Lampe ändern."""
        await self._st.licht.async_lampe_helligkeit_setzen(self._lampe, value)
