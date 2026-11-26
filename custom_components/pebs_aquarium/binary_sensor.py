"""Binärsensoren der Aquarium-Automatik."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)

from .entity import AquariumEntitaet
from .steuerung import AquariumConfigEntry, AquariumSteuerung

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AquariumBinaerBeschreibung(BinarySensorEntityDescription):
    """Woher ein Binärsensor seinen Zustand nimmt."""

    wert: Callable[[AquariumSteuerung], bool | None]
    attribute: Callable[[AquariumSteuerung], dict[str, Any]] | None = None
    vorhanden: Callable[[AquariumSteuerung], bool] = lambda st: True
    gruppe: str = "temperatur"
    uebersetzung: str | None = None
    platzhalter: dict[str, str] | None = None


def _feste() -> list[AquariumBinaerBeschreibung]:
    return [
        AquariumBinaerBeschreibung(
            key="heizstab_laeuft",
            device_class=BinarySensorDeviceClass.HEAT,
            wert=lambda st: st.ist_an(st.temperatur.heizstab),
            vorhanden=lambda st: st.temperatur.heizstab is not None,
        ),
        AquariumBinaerBeschreibung(
            key="kuehlung_laeuft",
            device_class=BinarySensorDeviceClass.COLD,
            wert=lambda st: st.ist_an(st.temperatur.kuehlung),
            vorhanden=lambda st: st.temperatur.kuehlung is not None,
        ),
        AquariumBinaerBeschreibung(
            key="sensorstoerung",
            device_class=BinarySensorDeviceClass.PROBLEM,
            wert=lambda st: st.temperatur.ausfall,
            attribute=lambda st: {
                "seit": st.temperatur.ausfall_seit.isoformat() if st.temperatur.ausfall_seit else None,
                "grund": st.temperatur.ausfall_grund,
            },
        ),
        AquariumBinaerBeschreibung(
            key="sensoren_uneinig",
            device_class=BinarySensorDeviceClass.PROBLEM,
            wert=lambda st: st.temperatur.lage.uneinig,
            attribute=lambda st: {"abweichung": st.temperatur.lage.abweichung},
            vorhanden=lambda st: st.temperatur.sensor_2 is not None,
        ),
        AquariumBinaerBeschreibung(
            key="temperaturalarm",
            device_class=BinarySensorDeviceClass.PROBLEM,
            wert=lambda st: st.temperatur.alarm is not None,
            attribute=lambda st: {"art": st.temperatur.alarm},
        ),
        AquariumBinaerBeschreibung(
            key="heizung_unwirksam",
            device_class=BinarySensorDeviceClass.PROBLEM,
            wert=lambda st: st.temperatur.heizphase.unwirksam,
            vorhanden=lambda st: st.temperatur.heizstab is not None,
        ),
        AquariumBinaerBeschreibung(
            key="filterpumpe_stoerung",
            device_class=BinarySensorDeviceClass.PROBLEM,
            gruppe="pumpe",
            wert=lambda st: st.pumpe.stoerung,
            attribute=lambda st: st.pumpe.stoerung_attribute(),
            vorhanden=lambda st: st.pumpe.pumpe is not None,
        ),
        AquariumBinaerBeschreibung(
            key="filterreinigung_faellig",
            device_class=BinarySensorDeviceClass.PROBLEM,
            gruppe="filter",
            wert=lambda st: st.pumpe.filter_faellig,
        ),
        AquariumBinaerBeschreibung(
            key="ph_alarm",
            device_class=BinarySensorDeviceClass.PROBLEM,
            gruppe="licht",
            wert=lambda st: st.licht.ph_alarm,
            vorhanden=lambda st: st.licht.ph_sensor is not None and st.licht.co2 is not None,
        ),
        AquariumBinaerBeschreibung(
            key="nachfuellen_laeuft",
            device_class=BinarySensorDeviceClass.RUNNING,
            gruppe="nachfuellen",
            wert=lambda st: st.nachfuellen.automat.laeuft,
            vorhanden=lambda st: st.nachfuellen.vorhanden,
        ),
        AquariumBinaerBeschreibung(
            key="nachfuellen_gesperrt",
            device_class=BinarySensorDeviceClass.PROBLEM,
            gruppe="nachfuellen",
            wert=lambda st: st.nachfuellen.automat.sperre is not None,
            attribute=lambda st: {"grund": st.nachfuellen.automat.sperre.value if st.nachfuellen.automat.sperre else None},
            vorhanden=lambda st: st.nachfuellen.vorhanden,
        ),
        AquariumBinaerBeschreibung(
            key="wasserstand_niedrig",
            gruppe="nachfuellen",
            wert=lambda st: st.nachfuellen.niedrig,
            vorhanden=lambda st: st.nachfuellen.vorhanden,
        ),
        AquariumBinaerBeschreibung(
            key="leckage",
            device_class=BinarySensorDeviceClass.MOISTURE,
            gruppe="nachfuellen",
            wert=lambda st: st.nachfuellen.leck_aktiv,
            attribute=lambda st: {
                "nass": [st.name(eid) for eid in st.nachfuellen.leck_nass],
                "seit": st.nachfuellen.leck_seit.isoformat() if st.nachfuellen.leck_seit else None,
                "quittieren_noetig": st.nachfuellen.leck_aktiv and not st.nachfuellen.leck_nass,
            },
            vorhanden=lambda st: st.nachfuellen.leck_vorhanden,
        ),
        AquariumBinaerBeschreibung(
            key="nicht_erreichbar",
            device_class=BinarySensorDeviceClass.PROBLEM,
            gruppe="erreichbarkeit",
            wert=lambda st: bool(st.erreichbarkeit.nicht_erreichbar()),
            attribute=lambda st: {
                "geraete": [st.erreichbarkeit.anzeigename(eid) for eid in st.erreichbarkeit.nicht_erreichbar()],
            },
        ),
    ]


def _duenger(st: AquariumSteuerung) -> list[AquariumBinaerBeschreibung]:
    return [
        AquariumBinaerBeschreibung(
            key=f"duenger_{nummer}_nachfuellen",
            uebersetzung="duenger_nachfuellen",
            platzhalter={"name": k.name},
            device_class=BinarySensorDeviceClass.PROBLEM,
            gruppe="duenger",
            wert=lambda s, n=nummer: s.duenger.kanaele[n].gemeldet is not None,
            attribute=lambda s, n=nummer: {"stufe": s.duenger.kanaele[n].gemeldet},
            vorhanden=lambda s, n=nummer: s.duenger.kanaele[n].rest_eid is not None or s.duenger.kanaele[n].berechnet,
        )
        for nummer, k in st.duenger.kanaele.items()
    ]


def beschreibungen(st: AquariumSteuerung) -> list[AquariumBinaerBeschreibung]:
    """Alle Binärsensoren, die es bei diesen Einstellungen gibt."""
    return [b for b in (*_feste(), *_duenger(st)) if b.vorhanden(st)]


def alle_schluessel() -> set[str]:
    """Übersetzungsschlüssel aller möglichen Binärsensoren."""
    return {b.key for b in _feste()} | {"duenger_nachfuellen"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Binärsensoren anlegen."""
    st = entry.runtime_data
    async_add_entities([AquariumBinaerSensor(st, b) for b in beschreibungen(st)])


class AquariumBinaerSensor(AquariumEntitaet, BinarySensorEntity):
    """Binärsensor nach Beschreibung."""

    entity_description: AquariumBinaerBeschreibung

    def __init__(self, st: AquariumSteuerung, beschreibung: AquariumBinaerBeschreibung) -> None:
        """Binärsensor anlegen."""
        super().__init__(
            st, "binary_sensor", beschreibung.key,
            gruppe=beschreibung.gruppe,
            uebersetzung=beschreibung.uebersetzung,
            platzhalter=beschreibung.platzhalter,
        )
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
