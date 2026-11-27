"""Attrappen der benötigten Home-Assistant-Schnittstellen für Tests ohne Home Assistant.

Nachgebildet ist nur, was die Integration nutzt – so lassen sich Abläufe,
Fehlerfälle und Einrichtungsseiten durchspielen. Ob die echte API genau so
aussieht, prüfen diese Tests nicht (dafür laufen hassfest und der echte Test im
eigenen Home Assistant).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import copy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum, StrEnum
import sys
import types
from typing import Any
from zoneinfo import ZoneInfo

ZEITZONE = ZoneInfo("Europe/Berlin")


class Uhr:
    """Von den Tests gesteuerte Uhr."""

    def __init__(self) -> None:
        self.jetzt = datetime(2026, 11, 26, 12, 0, tzinfo=ZEITZONE)

    def utcnow(self) -> datetime:
        return self.jetzt.astimezone(UTC)

    def now(self) -> datetime:
        return self.jetzt.astimezone(ZEITZONE)

    def as_local(self, wert: datetime) -> datetime:
        return wert.astimezone(ZEITZONE)

    def stellen(self, wert: datetime) -> None:
        self.jetzt = wert


UHR = Uhr()


def _modul(name: str, **inhalt: Any) -> types.ModuleType:
    modul = sys.modules.get(name) or types.ModuleType(name)
    for schluessel, wert in inhalt.items():
        setattr(modul, schluessel, wert)
    sys.modules[name] = modul
    if "." in name:
        eltern, _, kurz = name.rpartition(".")
        setattr(_modul(eltern), kurz, modul)
    else:
        modul.__path__ = []  # type: ignore[attr-defined]
    return modul


# ---------------------------------------------------------------- voluptuous


class Marker:
    def __init__(self, schema: str, default: Any = None, description: Any = None) -> None:
        self.schema = schema
        self.default = default
        self.description = description

    def __hash__(self) -> int:
        return hash(self.schema)

    def __eq__(self, anderes: object) -> bool:
        return str(anderes) == self.schema if not isinstance(anderes, Marker) else anderes.schema == self.schema

    def __str__(self) -> str:
        return self.schema


class Required(Marker):
    pass


class Optional(Marker):
    pass


class Schema:
    def __init__(self, schema: dict[Any, Any]) -> None:
        self.schema = schema

    def __call__(self, daten: Any) -> Any:
        return daten


class Abschnitt:
    def __init__(self, schema: Schema, optionen: dict[str, Any] | None = None) -> None:
        self.schema = schema
        self.optionen = optionen or {}


# ---------------------------------------------------------------- core


def callback(funktion: Callable[..., Any]) -> Callable[..., Any]:
    funktion._hass_callback = True  # type: ignore[attr-defined] – wie Home Assistant: läuft in der Ereignisschleife
    return funktion


class HomeAssistantError(Exception):
    def __init__(self, *args: Any, translation_domain: str | None = None,
                 translation_key: str | None = None,
                 translation_placeholders: dict[str, str] | None = None) -> None:
        super().__init__(*args)
        self.translation_domain = translation_domain
        self.translation_key = translation_key
        self.translation_placeholders = translation_placeholders


class ServiceValidationError(HomeAssistantError):
    pass


@dataclass
class State:
    entity_id: str
    state: str
    attributes: dict[str, Any] = field(default_factory=dict)
    last_changed: datetime = field(default_factory=UHR.utcnow)
    last_updated: datetime = field(default_factory=UHR.utcnow)
    last_reported: datetime = field(default_factory=UHR.utcnow)

    @property
    def name(self) -> str:
        return self.attributes.get("friendly_name", self.entity_id)


class Ereignis:
    def __init__(self, daten: dict[str, Any]) -> None:
        self.data = daten


class Zustaende:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass
        self._werte: dict[str, State] = {}

    def get(self, entity_id: str) -> State | None:
        return self._werte.get(entity_id)

    def entfernen(self, entity_id: str) -> None:
        alt = self._werte.pop(entity_id, None)
        self._melden(entity_id, None, alt)

    def setzen(self, entity_id: str, wert: Any, attribute: dict[str, Any] | None = None) -> None:
        alt = self._werte.get(entity_id)
        text = str(wert)
        if attribute is None:
            attribute = dict(alt.attributes) if alt else {}
        jetzt = UHR.utcnow()
        geaendert = jetzt if alt is None or alt.state != text else alt.last_changed
        neu = State(entity_id, text, attribute, geaendert, jetzt, jetzt)
        self._werte[entity_id] = neu
        self._melden(entity_id, neu, alt)

    def _melden(self, entity_id: str, neu: State | None, alt: State | None) -> None:
        for ids, rueckruf in list(self._hass.zustands_beobachter):
            if entity_id in ids:
                rueckruf(Ereignis({"entity_id": entity_id, "new_state": neu, "old_state": alt}))


class Dienste:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass
        self.aufrufe: list[tuple[str, str, dict[str, Any]]] = []
        self.fehler: dict[tuple[str, str, str | None], Exception] = {}
        self.notify = ["mobile_app_handy", "persistent_notification", "send_message"]
        self.reagieren = True
        #: Antworten von Diensten (domain, dienst) → Funktion(daten) → Antwort
        self.antworten: dict[tuple[str, str], Callable[[dict[str, Any]], Any]] = {}

    async def async_call(self, domain: str, dienst: str, daten: dict[str, Any],
                         blocking: bool = False, return_response: bool = False, **_: Any) -> Any:
        await asyncio.sleep(0)
        self.aufrufe.append((domain, dienst, copy.deepcopy(daten)))
        eid = daten.get("entity_id")
        if (fehler := self.fehler.get((domain, dienst, eid if isinstance(eid, str) else None))) is not None:
            raise fehler
        if (antwort := self.antworten.get((domain, dienst))) is not None:
            return antwort(copy.deepcopy(daten))
        if not self.reagieren:
            return None
        if domain == "select" and dienst == "select_option":
            zustand = self._hass.states.get(eid)
            self._hass.states.setzen(eid, daten["option"], dict(zustand.attributes) if zustand else {})
        elif domain == "homeassistant" and dienst in ("turn_on", "turn_off"):
            self._hass.states.setzen(eid, "on" if dienst == "turn_on" else "off")
        elif domain == "light" and dienst == "turn_on":
            zustand = self._hass.states.get(eid)
            attribute = dict(zustand.attributes) if zustand else {}
            attribute["brightness"] = round(daten.get("brightness_pct", 100) * 2.55)
            self._hass.states.setzen(eid, "on", attribute)

    def async_services(self) -> dict[str, dict[str, object]]:
        return {"notify": {name: object() for name in self.notify}}

    def gefiltert(self, domain: str, dienst: str | None = None) -> list[dict[str, Any]]:
        return [d for (dom, srv, d) in self.aufrufe if dom == domain and (dienst is None or srv == dienst)]

    def schaltungen(self, entity_id: str) -> list[str]:
        return [
            srv for (dom, srv, d) in self.aufrufe
            if dom in ("homeassistant", "light") and d.get("entity_id") == entity_id
        ]


class Konfiguration:
    language = "de"
    components = {"logbook", "recorder"}
    config_dir = "/nicht/vorhanden"

    def path(self, *teile: str) -> str:
        return "/".join([self.config_dir, *teile])


class Anmeldung:
    """hass.auth: nur der Besitzer (für das Profil mit dem Datumsformat)."""

    def __init__(self) -> None:
        self.besitzer: Any = None

    async def async_get_owner(self) -> Any:
        return self.besitzer


class Eintraege:
    def __init__(self) -> None:
        self.liste: list[ConfigEntry] = []

    def async_entries(self, domain: str | None = None) -> list[ConfigEntry]:
        return [e for e in self.liste if domain is None or e.domain == domain]

    def async_get_entry(self, entry_id: str) -> Any:
        return self._fremde.get(entry_id) if hasattr(self, "_fremde") else None

    async def async_forward_entry_setups(self, entry: ConfigEntry, plattformen: list[str]) -> None:
        hass = entry.hass
        for plattform in plattformen:
            modul = __import__(f"custom_components.pebs_aquarium.{plattform}", fromlist=["x"])
            neue: list[Any] = []
            await modul.async_setup_entry(hass, entry, lambda entitaeten, neue=neue: neue.extend(entitaeten))
            for entitaet in neue:
                entitaet.hass = hass
                assert entitaet.entity_id, entitaet
                assert entitaet.entity_id not in hass.entitaeten, entitaet.entity_id
                await entitaet.async_added_to_hass()
                hass.entitaeten[entitaet.entity_id] = entitaet
                hass.registry[(plattform, entitaet.unique_id)] = entitaet.entity_id
                info = entitaet._attr_device_info
                if info is not None:  # wie Home Assistant: Gerät der Entität anlegen
                    DeviceRegistry(hass).async_get_or_create(
                        config_entry_id=entry.entry_id, identifiers=info.identifiers, name=info.name,
                        via_device=info.via_device, via_device_id=info.via_device_id,
                    )

    async def async_unload_platforms(self, entry: ConfigEntry, plattformen: list[str]) -> bool:
        hass = entry.hass
        for eid, entitaet in list(hass.entitaeten.items()):
            for rueckruf in getattr(entitaet, "_beim_entfernen", []):
                rueckruf()
            del hass.entitaeten[eid]
        return True


class Timer:
    def __init__(self, faellig: datetime, rueckruf: Callable[[datetime], None]) -> None:
        self.faellig = faellig
        self.rueckruf = rueckruf
        self.abgebrochen = False


class FakeHass:
    def __init__(self) -> None:
        self.states = Zustaende(self)
        self.services = Dienste(self)
        self.config = Konfiguration()
        self.config_entries = Eintraege()
        self.zustands_beobachter: list[tuple[set[str], Callable[[Any], None]]] = []
        self.intervalle: list[Callable[[datetime], None]] = []
        self.timer: list[Timer] = []
        self.gestartet: list[Callable[[Any], Any]] = []
        self.aufgaben: list[asyncio.Task[Any]] = []
        self.entitaeten: dict[str, Any] = {}
        self.registry: dict[tuple[str, str], str] = {}
        self.registry_eintraege: dict[str, Any] = {}
        self.geraete: dict[str, Any] = {}
        self.auth = Anmeldung()

    async def async_add_executor_job(self, funktion: Callable[..., Any], *argumente: Any) -> Any:
        return funktion(*argumente)

    def minute(self) -> None:
        """Einen Minutentakt auslösen."""
        for rueckruf in list(self.intervalle):
            rueckruf(UHR.utcnow())

    def timer_ausloesen(self) -> None:
        """Fällige Timer auslösen."""
        for timer in sorted(list(self.timer), key=lambda t: t.faellig):
            if not timer.abgebrochen and timer.faellig <= UHR.utcnow():
                timer.abgebrochen = True
                self.timer.remove(timer)
                timer.rueckruf(UHR.utcnow())


def async_track_state_change_event(hass: FakeHass, ids: list[str], rueckruf: Callable[[Any], None]) -> Callable[[], None]:
    eintrag = (set(ids), rueckruf)
    hass.zustands_beobachter.append(eintrag)
    return lambda: hass.zustands_beobachter.remove(eintrag)


def async_track_time_interval(hass: FakeHass, rueckruf: Callable[[datetime], None], intervall: timedelta) -> Callable[[], None]:
    hass.intervalle.append(rueckruf)
    return lambda: hass.intervalle.remove(rueckruf)


def async_call_later(hass: FakeHass, verzoegerung: float, rueckruf: Callable[[datetime], None]) -> Callable[[], None]:
    timer = Timer(UHR.utcnow() + timedelta(seconds=verzoegerung), rueckruf)
    hass.timer.append(timer)

    def abbrechen() -> None:
        timer.abgebrochen = True
        if timer in hass.timer:
            hass.timer.remove(timer)

    return abbrechen


def async_at_started(hass: FakeHass, rueckruf: Callable[[Any], Any]) -> Callable[[], None]:
    hass.gestartet.append(rueckruf)
    return lambda: None


class Store:
    daten: dict[str, Any] = {}

    def __init__(self, hass: FakeHass, version: int, schluessel: str) -> None:
        self.schluessel = schluessel

    def __class_getitem__(cls, _: Any) -> type[Store]:
        return cls

    async def async_load(self) -> Any:
        return copy.deepcopy(Store.daten.get(self.schluessel))

    async def async_save(self, inhalt: Any) -> None:
        await asyncio.sleep(0)
        Store.daten[self.schluessel] = copy.deepcopy(inhalt)

    def async_delay_save(self, liefern: Callable[[], Any], verzoegerung: float = 0) -> None:
        Store.daten[self.schluessel] = copy.deepcopy(liefern())

    async def async_remove(self) -> None:
        Store.daten.pop(self.schluessel, None)


class ConfigEntryState(Enum):
    LOADED = "loaded"
    SETUP_IN_PROGRESS = "setup_in_progress"
    SETUP_RETRY = "setup_retry"


class ConfigEntry:
    def __init__(self, hass: FakeHass, options: dict[str, Any], *, entry_id: str = "eintrag1",
                 title: str = "Aquarium", domain: str = "pebs_aquarium") -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.title = title
        self.domain = domain
        self.options = options
        self.data: dict[str, Any] = {}
        self.runtime_data: Any = None
        self.state = ConfigEntryState.LOADED
        self.reason: str | None = None
        self.beim_entladen: list[Callable[[], Any]] = []

    def __class_getitem__(cls, _: Any) -> type[ConfigEntry]:
        return cls

    def async_create_background_task(self, hass: FakeHass, coro: Any, name: str, eager_start: bool = True) -> asyncio.Task[Any]:
        aufgabe = asyncio.Task(coro, loop=asyncio.get_running_loop(), eager_start=True)
        self.hass.aufgaben.append(aufgabe)
        return aufgabe

    def async_on_unload(self, funktion: Callable[[], Any]) -> None:
        self.beim_entladen.append(funktion)

    def add_update_listener(self, zuhoerer: Any) -> Callable[[], None]:
        return lambda: None


class FlowHandler:
    hass: FakeHass

    def async_show_form(self, *, step_id: str, data_schema: Any = None, errors: dict[str, str] | None = None,
                        description_placeholders: dict[str, str] | None = None, **_: Any) -> dict[str, Any]:
        return {"type": "form", "step_id": step_id, "data_schema": data_schema, "errors": errors or {}}

    def async_show_menu(self, *, step_id: str, menu_options: list[str], **_: Any) -> dict[str, Any]:
        return {"type": "menu", "step_id": step_id, "menu_options": list(menu_options)}

    def async_create_entry(self, *, data: Any, title: str | None = None, options: Any = None, **_: Any) -> dict[str, Any]:
        return {"type": "create_entry", "title": title, "data": data, "options": options}


class ConfigFlow(FlowHandler):
    def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.domain = domain


class OptionsFlow(FlowHandler):
    config_entry: ConfigEntry


class OptionsFlowWithReload(OptionsFlow):
    pass


# ---------------------------------------------------------------- Entitäten


class Entity:
    hass: Any = None
    entity_id: str | None = None
    entity_description: Any = None
    _attr_has_entity_name = False
    _attr_should_poll = True
    _attr_unique_id: str | None = None
    _attr_device_info: Any = None
    _attr_translation_key: str | None = None
    _attr_translation_placeholders: dict[str, str] | None = None
    _attr_entity_category: Any = None

    @property
    def unique_id(self) -> str | None:
        return self._attr_unique_id

    @property
    def translation_key(self) -> str | None:
        return self._attr_translation_key

    async def async_added_to_hass(self) -> None:
        pass

    def async_on_remove(self, funktion: Callable[[], None]) -> None:
        self.__dict__.setdefault("_beim_entfernen", []).append(funktion)

    def async_write_ha_state(self) -> None:
        if self.hass is None:
            raise RuntimeError("Entität ist nicht hinzugefügt")
        self.__dict__["schreibvorgaenge"] = self.__dict__.get("schreibvorgaenge", 0) + 1


@dataclass(frozen=True, kw_only=True)
class EntityDescription:
    key: str
    translation_key: str | None = None
    device_class: Any = None
    entity_category: Any = None
    name: Any = None
    icon: str | None = None


@dataclass(frozen=True, kw_only=True)
class SensorEntityDescription(EntityDescription):
    options: list[str] | None = None
    native_unit_of_measurement: str | None = None
    state_class: Any = None
    suggested_display_precision: int | None = None


@dataclass(frozen=True, kw_only=True)
class BinarySensorEntityDescription(EntityDescription):
    pass


@dataclass(frozen=True, kw_only=True)
class SwitchEntityDescription(EntityDescription):
    pass


@dataclass(frozen=True, kw_only=True)
class ButtonEntityDescription(EntityDescription):
    pass


@dataclass(frozen=True, kw_only=True)
class NumberEntityDescription(EntityDescription):
    native_min_value: float | None = None
    native_max_value: float | None = None
    native_step: float | None = None
    native_unit_of_measurement: str | None = None
    mode: Any = None


class SensorDeviceClass(StrEnum):
    ENUM = "enum"
    TIMESTAMP = "timestamp"
    DATE = "date"
    DURATION = "duration"
    TEMPERATURE = "temperature"
    POWER = "power"
    ENERGY = "energy"
    MONETARY = "monetary"
    WATER = "water"
    VOLUME = "volume"
    VOLUME_STORAGE = "volume_storage"


class SensorStateClass(StrEnum):
    MEASUREMENT = "measurement"
    TOTAL = "total"
    TOTAL_INCREASING = "total_increasing"


class BinarySensorDeviceClass(StrEnum):
    RUNNING = "running"
    PROBLEM = "problem"
    HEAT = "heat"
    COLD = "cold"
    MOISTURE = "moisture"


class NumberMode(StrEnum):
    AUTO = "auto"
    BOX = "box"
    SLIDER = "slider"


class EntityCategory(StrEnum):
    CONFIG = "config"
    DIAGNOSTIC = "diagnostic"


class SensorEntity(Entity):
    pass


class BinarySensorEntity(Entity):
    pass


class ButtonEntity(Entity):
    pass


class SwitchEntity(Entity):
    pass


class SelectEntity(Entity):
    pass


class NumberEntity(Entity):
    pass


class DateEntity(Entity):
    pass


class TimeEntity(Entity):
    pass


class TextEntity(Entity):
    pass


class TextMode(StrEnum):
    TEXT = "text"
    PASSWORD = "password"


class Platform(StrEnum):
    BINARY_SENSOR = "binary_sensor"
    BUTTON = "button"
    DATE = "date"
    NUMBER = "number"
    SELECT = "select"
    SENSOR = "sensor"
    SWITCH = "switch"
    TEXT = "text"
    TIME = "time"


@dataclass(kw_only=True)
class DeviceInfo:
    identifiers: set[tuple[str, str]]
    name: str
    manufacturer: str | None = None
    model: str | None = None
    sw_version: str | None = None
    via_device: tuple[str, str] | None = None
    via_device_id: str | None = None


@dataclass
class RegistryEintrag:
    entity_id: str
    unique_id: str = ""
    platform: str = "test"
    config_entry_id: str | None = None
    device_id: str | None = None
    disabled_by: str | None = None
    device_class: str | None = None
    original_device_class: str | None = None


class EntityRegistry:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass

    def async_get_entity_id(self, domain: str, plattform: str, unique_id: str) -> str | None:
        return self._hass.registry.get((domain, unique_id))

    def async_get(self, entity_id: str) -> RegistryEintrag | None:
        return self._hass.registry_eintraege.get(entity_id)

    def async_remove(self, entity_id: str) -> None:
        self._hass.registry_eintraege.pop(entity_id, None)
        self._hass.entfernte_entitaeten = [*getattr(self._hass, "entfernte_entitaeten", []), entity_id]


_REGISTRIES: dict[int, EntityRegistry] = {}


def er_async_get(hass: FakeHass) -> EntityRegistry:
    return EntityRegistry(hass)


def async_entries_for_config_entry(registry: EntityRegistry, entry_id: str) -> list[RegistryEintrag]:
    return [e for e in registry._hass.registry_eintraege.values() if e.config_entry_id == entry_id]


def async_entries_for_device(registry: EntityRegistry, device_id: str) -> list[RegistryEintrag]:
    return [e for e in registry._hass.registry_eintraege.values() if e.device_id == device_id]


@dataclass
class Geraet:
    id: str
    name: str
    name_by_user: str | None = None
    identifiers: set[tuple[str, str]] = field(default_factory=set)
    area_id: str | None = None
    labels: set[str] = field(default_factory=set)
    via_device_id: str | None = None
    config_entry_id: str | None = None


class DeviceRegistry:
    def __init__(self, hass: FakeHass) -> None:
        self._hass = hass

    def async_get(self, device_id: str) -> Geraet | None:
        return self._hass.geraete.get(device_id)

    def async_get_device(self, identifiers: set[tuple[str, str]] | None = None, connections: Any = None) -> Geraet | None:
        for geraet in self._hass.geraete.values():
            if identifiers and geraet.identifiers & set(identifiers):
                return geraet
        return None

    def async_get_device_by_identifier(self, kennung: tuple[str, str], config_entry_id: str) -> Geraet | None:
        for geraet in self._hass.geraete.values():
            if kennung in geraet.identifiers and geraet.config_entry_id in (config_entry_id, None):
                return geraet
        return None

    def async_get_or_create(
        self, *, config_entry_id: str, identifiers: set[tuple[str, str]], name: str | None = None,
        via_device: tuple[str, str] | None = None, via_device_id: str | None = None, **_weitere: Any,
    ) -> Geraet:
        geraet = self.async_get_device(identifiers=identifiers)
        if geraet is None:
            geraet = Geraet(id=f"geraet{len(self._hass.geraete) + 1}", name=name or "", identifiers=set(identifiers),
                            config_entry_id=config_entry_id)
            self._hass.geraete[geraet.id] = geraet
        if name:
            geraet.name = name
        if via_device:
            oben = self.async_get_device(identifiers={via_device})
            geraet.via_device_id = oben.id if oben else None
        if via_device_id:
            geraet.via_device_id = via_device_id
        return geraet

    def async_update_device(self, device_id: str, **aenderungen: Any) -> Geraet:
        geraet = self._hass.geraete[device_id]
        for schluessel, wert in aenderungen.items():
            setattr(geraet, schluessel, wert)
        return geraet


def dr_async_get(hass: FakeHass) -> DeviceRegistry:
    return DeviceRegistry(hass)


# ---------------------------------------------------------------- Selektoren


class _Selektor:
    def __init__(self, konfig: Any = None) -> None:
        self.konfig = konfig or {}


class NumberSelectorMode(StrEnum):
    BOX = "box"


class SelectSelectorMode(StrEnum):
    DROPDOWN = "dropdown"
    LIST = "list"


def _konfig(**werte: Any) -> dict[str, Any]:
    return dict(werte)


SONNE: dict[str, datetime] = {}


def get_astral_event_date(hass: FakeHass, ereignis: str, tag: Any) -> datetime | None:
    return SONNE.get(f"{ereignis}:{tag.isoformat()}")


def installieren() -> None:
    """Attrappen als Module registrieren."""
    _modul("voluptuous", Required=Required, Optional=Optional, Schema=Schema, Marker=Marker)
    _modul("homeassistant")
    _modul(
        "homeassistant.const",
        Platform=Platform,
        EntityCategory=EntityCategory,
        STATE_ON="on",
        STATE_OFF="off",
        STATE_UNAVAILABLE="unavailable",
        STATE_UNKNOWN="unknown",
        CONF_NAME="name",
    )
    _modul("homeassistant.core", callback=callback, HomeAssistant=FakeHass, State=State)
    _modul("homeassistant.exceptions", HomeAssistantError=HomeAssistantError, ServiceValidationError=ServiceValidationError)
    _modul(
        "homeassistant.config_entries",
        ConfigEntry=ConfigEntry,
        ConfigEntryState=ConfigEntryState,
        ConfigFlow=ConfigFlow,
        ConfigFlowResult=dict,
        OptionsFlow=OptionsFlow,
        OptionsFlowWithReload=OptionsFlowWithReload,
    )
    _modul("homeassistant.data_entry_flow", section=Abschnitt)
    _modul("homeassistant.helpers")
    _modul(
        "homeassistant.helpers.selector",
        TextSelector=_Selektor,
        EntitySelector=_Selektor,
        NumberSelector=_Selektor,
        TimeSelector=_Selektor,
        SelectSelector=_Selektor,
        BooleanSelector=_Selektor,
        EntitySelectorConfig=_konfig,
        NumberSelectorConfig=_konfig,
        SelectSelectorConfig=_konfig,
        SelectOptionDict=_konfig,
        NumberSelectorMode=NumberSelectorMode,
        SelectSelectorMode=SelectSelectorMode,
    )
    _modul(
        "homeassistant.helpers.entity_registry",
        async_get=er_async_get,
        async_entries_for_config_entry=async_entries_for_config_entry,
        async_entries_for_device=async_entries_for_device,
    )
    _modul("homeassistant.helpers.device_registry", DeviceInfo=DeviceInfo, async_get=dr_async_get,
           DeviceRegistry=DeviceRegistry, DeviceEntry=Geraet)
    _modul(
        "homeassistant.helpers.event",
        async_track_state_change_event=async_track_state_change_event,
        async_track_time_interval=async_track_time_interval,
        async_call_later=async_call_later,
    )
    _modul("homeassistant.helpers.start", async_at_started=async_at_started)
    _modul("homeassistant.helpers.storage", Store=Store)
    _modul("homeassistant.helpers.entity", Entity=Entity)
    _modul("homeassistant.helpers.entity_platform")
    _modul("homeassistant.helpers.sun", get_astral_event_date=get_astral_event_date)
    _modul("homeassistant.util")
    _modul("homeassistant.util.dt", utcnow=UHR.utcnow, now=UHR.now, as_local=UHR.as_local)
    _modul("homeassistant.components")
    _modul(
        "homeassistant.components.sensor",
        SensorEntity=SensorEntity,
        SensorEntityDescription=SensorEntityDescription,
        SensorDeviceClass=SensorDeviceClass,
        SensorStateClass=SensorStateClass,
    )
    _modul(
        "homeassistant.components.binary_sensor",
        BinarySensorEntity=BinarySensorEntity,
        BinarySensorEntityDescription=BinarySensorEntityDescription,
        BinarySensorDeviceClass=BinarySensorDeviceClass,
    )
    _modul("homeassistant.components.button", ButtonEntity=ButtonEntity, ButtonEntityDescription=ButtonEntityDescription)
    _modul("homeassistant.components.switch", SwitchEntity=SwitchEntity, SwitchEntityDescription=SwitchEntityDescription)
    _modul("homeassistant.components.select", SelectEntity=SelectEntity)
    _modul(
        "homeassistant.components.number",
        NumberEntity=NumberEntity,
        NumberEntityDescription=NumberEntityDescription,
        NumberMode=NumberMode,
    )
    _modul("homeassistant.components.date", DateEntity=DateEntity)
    _modul("homeassistant.components.time", TimeEntity=TimeEntity)
    _modul("homeassistant.components.text", TextEntity=TextEntity, TextMode=TextMode)
