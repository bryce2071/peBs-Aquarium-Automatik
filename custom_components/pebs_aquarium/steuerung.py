"""Zentrale Steuerung: verbindet die Bausteine mit Home Assistant."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Callable, Coroutine
from datetime import date, datetime, time, timedelta
import inspect
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BENACHRICHTIGEN,
    CONF_LICHT_ZEITQUELLE,
    DOMAIN,
    EINSTELLUNGEN_STANDARD,
    HERSTELLER,
    MODELL,
    P_CO2_WERKTAG,
    P_CO2_WOCHENENDE,
    P_LICHT_WERKTAG,
    P_LICHT_WOCHENENDE,
    PLAENE_STANDARD,
    PLAN_SONNE,
    SCHALT_WIEDERHOLUNG,
    SCHALTER_STANDARD,
    SPEICHER_VERSION,
    SPEICHER_VERZOEGERUNG_S,
    STANDARDWERTE,
    TAKT_S,
    VERSION,
    ZEITEN_STANDARD,
    ZEITQUELLE_SONNE,
)
from .bereiche import BEREICHE, SYSTEM, bereich_name
from .datum import datum_text, datumsformat, kurzformat
from .hilfen import als_zahl, kurzname, zeit_aus_text
from .texte import sprache_von, text
from .zeitplan import PlanFehler, plan_aus_zeiten, plan_lesen, plan_text

if TYPE_CHECKING:
    from homeassistant.core import Event, EventStateChangedData

    from .b_duenger import DuengerBaustein
    from .b_energie import EnergieBaustein
    from .b_erreichbarkeit import ErreichbarkeitsBaustein
    from .b_licht import LichtBaustein
    from .b_nachfuellen import NachfuellBaustein
    from .b_pumpe import PumpenBaustein
    from .b_temperatur import TemperaturBaustein
    from .b_wasserwechsel import WasserwechselBaustein

_LOGGER = logging.getLogger(__package__)

type AquariumConfigEntry = ConfigEntry[AquariumSteuerung]

NICHT_DA = (STATE_UNAVAILABLE, STATE_UNKNOWN)

#: Seit Home Assistant 2026.11 verweisen Untergeräte über die Geräte-ID (``via_device_id``) auf ihr Hauptgerät.
VIA_DEVICE_ID = "via_device_id" in getattr(DeviceInfo, "__annotations__", {}) or (
    "via_device_id" in inspect.signature(dr.DeviceRegistry.async_get_or_create).parameters
)


def geraet_suchen(registry: dr.DeviceRegistry, kennung: tuple[str, str], entry_id: str) -> dr.DeviceEntry | None:
    """Gerät zu einer Kennung – ab Home Assistant 2026.10 auf den eigenen Eintrag beschränkt."""
    if hasattr(registry, "async_get_device_by_identifier"):
        return registry.async_get_device_by_identifier(kennung, entry_id)
    return registry.async_get_device(identifiers={kennung})


class Baustein:
    """Gemeinsame Schnittstelle der Bausteine."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Zur Steuerung gehören."""
        self.st = st

    def entitaeten(self) -> dict[str, str]:
        """Beobachtete Entitäten → Rolle (für Erreichbarkeit und Meldungen)."""
        return {}

    def laden(self, daten: dict[str, Any]) -> None:
        """Gespeicherten Zustand übernehmen."""

    def speichern(self) -> dict[str, Any]:
        """Zustand zum Speichern."""
        return {}

    def starten(self, jetzt: datetime) -> None:
        """Home Assistant ist gestartet."""

    def stoppen(self) -> None:
        """Integration wird entladen."""

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """Eine beobachtete Entität hat sich geändert."""

    def takt(self, jetzt: datetime) -> None:
        """Minutentakt."""


class AquariumSteuerung:
    """Hält Einstellungen, Zustand und Bausteine eines Aquariums."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Bausteine nach den Optionen anlegen."""
        # Spät importieren: die Bausteine importieren ihrerseits Baustein von hier.
        from .b_duenger import DuengerBaustein  # noqa: PLC0415
        from .b_energie import EnergieBaustein  # noqa: PLC0415
        from .b_erreichbarkeit import ErreichbarkeitsBaustein  # noqa: PLC0415
        from .b_licht import LichtBaustein  # noqa: PLC0415
        from .b_nachfuellen import NachfuellBaustein  # noqa: PLC0415
        from .b_pumpe import PumpenBaustein  # noqa: PLC0415
        from .b_temperatur import TemperaturBaustein  # noqa: PLC0415
        from .b_wasserwechsel import WasserwechselBaustein  # noqa: PLC0415

        self.hass = hass
        self.entry = entry
        self.optionen: dict[str, Any] = {**STANDARDWERTE, **entry.options}
        self.sprache = sprache_von(getattr(hass.config, "language", "de"))
        self.praefix = kurzname(entry.title)
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer=HERSTELLER,
            model=MODELL,
            sw_version=VERSION,
        )
        haupt = geraet_suchen(dr.async_get(hass), (DOMAIN, entry.entry_id), entry.entry_id)
        #: Geräte-ID des Aquariums (Hauptgerät) – darauf verweisen die Untergeräte
        self.hauptgeraet_id: str | None = haupt.id if haupt is not None else None
        #: Name des Hauptgeräts, wie er in Home Assistant steht (auch umbenannt) – Basis der Untergeräte
        self.geraetename: str = (haupt.name_by_user or haupt.name) if haupt is not None else entry.title
        #: Untergeräte, die schon Raum und Labels des Hauptgeräts bekommen haben
        self.untergeraete: set[str] = set()
        #: Datumsformat aus den Einstellungen (wird beim Laden aus dem Profil ermittelt)
        self.datumsformat: str = datumsformat(getattr(hass.config, "language", None))
        self._speicher: Store[dict[str, Any]] = Store(
            hass, SPEICHER_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.einstellungen: dict[str, float] = dict(EINSTELLUNGEN_STANDARD)
        self.zeiten: dict[str, str] = dict(ZEITEN_STANDARD)
        self.plaene: dict[str, str] = dict(PLAENE_STANDARD)
        if self.optionen.get(CONF_LICHT_ZEITQUELLE) == ZEITQUELLE_SONNE:
            self.plaene[P_LICHT_WERKTAG] = self.plaene[P_LICHT_WOCHENENDE] = PLAN_SONNE
        self.schalter: dict[str, bool] = dict(SCHALTER_STANDARD)
        self.unique_ids: set[str] = set()
        self.bereit = False
        self.bereit_seit: datetime | None = None
        self._zuhoerer: dict[str, list[Callable[[], None]]] = defaultdict(list)
        self._abmelden: list[Callable[[], None]] = []
        self._befehle: dict[str, tuple[Any, datetime]] = {}
        self._sperren: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

        self.temperatur: TemperaturBaustein = TemperaturBaustein(self)
        self.energie: EnergieBaustein = EnergieBaustein(self)
        self.pumpe: PumpenBaustein = PumpenBaustein(self)
        self.licht: LichtBaustein = LichtBaustein(self)
        self.nachfuellen: NachfuellBaustein = NachfuellBaustein(self)
        self.duenger: DuengerBaustein = DuengerBaustein(self)
        self.erreichbarkeit: ErreichbarkeitsBaustein = ErreichbarkeitsBaustein(self)
        self.wasserwechsel: WasserwechselBaustein = WasserwechselBaustein(self)
        self.bausteine: list[Baustein] = [
            self.nachfuellen,  # zuerst: Leckage beeinflusst alle anderen
            self.temperatur,
            self.pumpe,
            self.licht,
            self.energie,
            self.duenger,
            self.wasserwechsel,
            self.erreichbarkeit,
        ]

    # ------------------------------------------------------------------ Zeit

    @staticmethod
    def utc() -> datetime:
        """Jetzt in UTC."""
        return dt_util.utcnow()

    @staticmethod
    def lokal(zeitpunkt: datetime | None = None) -> datetime:
        """Zeitpunkt (Standard: jetzt) in Ortszeit."""
        return dt_util.as_local(zeitpunkt) if zeitpunkt is not None else dt_util.now()

    def heute(self) -> date:
        """Heutiges Datum in Ortszeit."""
        return self.lokal().date()

    def datum_text(self, wert: date | datetime | None) -> str | None:
        """Datum im Format aus den Einstellungen, z. B. „27.11.2026“."""
        return datum_text(wert, self.datumsformat)

    @property
    def datumsformat_kurz(self) -> str:
        """Datumsformat ohne Jahr, z. B. „%d.%m.“."""
        return kurzformat(self.datumsformat)

    def datums_attribute(self) -> dict[str, str]:
        """Formate für Dashboard-Vorlagen (``strftime``-Muster)."""
        return {"datumsformat": self.datumsformat, "datumsformat_kurz": self.datumsformat_kurz}

    # ------------------------------------------------------------------ Geräte

    def geraet_info(self, bereich: str) -> DeviceInfo:
        """Gerät eines Bereichs: Untergerät unter dem Aquarium; „system“ ist das Aquarium selbst."""
        if bereich == SYSTEM:
            return self.device_info
        name = bereich_name(bereich, self.sprache)
        daten: dict[str, Any] = {
            "identifiers": {(DOMAIN, f"{self.entry.entry_id}_{bereich}")},
            "name": f"{self.geraetename} {name}",
            "manufacturer": HERSTELLER,
            "model": f"{MODELL} – {name}",
            "sw_version": VERSION,
        }
        if VIA_DEVICE_ID and self.hauptgeraet_id:
            daten["via_device_id"] = self.hauptgeraet_id
        else:
            daten["via_device"] = (DOMAIN, self.entry.entry_id)
        return DeviceInfo(**daten)

    @callback
    def hauptgeraet_anlegen(self) -> None:
        """Das Aquarium als Gerät anlegen, bevor die Untergeräte darauf verweisen."""
        haupt = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={(DOMAIN, self.entry.entry_id)},
            name=self.entry.title,
            manufacturer=HERSTELLER,
            model=MODELL,
            sw_version=VERSION,
        )
        self.hauptgeraet_id = haupt.id

    @callback
    def untergeraete_einrichten(self) -> None:
        """Neue Untergeräte einmalig in den Raum des Aquariums legen und seine Labels übernehmen."""
        registry = dr.async_get(self.hass)
        haupt = geraet_suchen(registry, (DOMAIN, self.entry.entry_id), self.entry.entry_id)
        if haupt is None:
            return
        neu = False
        for bereich in BEREICHE:
            if bereich in self.untergeraete:
                continue
            geraet = geraet_suchen(registry, (DOMAIN, f"{self.entry.entry_id}_{bereich}"), self.entry.entry_id)
            if geraet is None:
                continue
            aenderungen: dict[str, Any] = {}
            if haupt.area_id and not geraet.area_id:
                aenderungen["area_id"] = haupt.area_id
            if haupt.labels and not geraet.labels:
                aenderungen["labels"] = set(haupt.labels)
            if aenderungen:
                registry.async_update_device(geraet.id, **aenderungen)
            self.untergeraete.add(bereich)
            neu = True
        if neu:
            self.speichern_spaeter()

    # ------------------------------------------------------------------ Zustände

    def zustand(self, entity_id: str | None) -> State | None:
        """Zustand einer Entität."""
        return self.hass.states.get(entity_id) if entity_id else None

    def verfuegbar(self, entity_id: str | None) -> bool:
        """Liefert die Entität einen Zustand?"""
        zustand = self.zustand(entity_id)
        return zustand is not None and zustand.state not in NICHT_DA

    def ist_an(self, entity_id: str | None) -> bool | None:
        """„on“ → True, „off“ → False, sonst None."""
        zustand = self.zustand(entity_id)
        if zustand is None:
            return None
        if zustand.state == STATE_ON:
            return True
        if zustand.state == STATE_OFF:
            return False
        return None

    def zahl(self, entity_id: str | None) -> float | None:
        """Zustand als Zahl."""
        zustand = self.zustand(entity_id)
        return None if zustand is None else als_zahl(zustand.state)

    def name(self, entity_id: str | None) -> str:
        """Anzeigename einer Entität."""
        zustand = self.zustand(entity_id)
        if zustand is not None and zustand.name:
            return str(zustand.name)
        return entity_id or "?"

    @property
    def leck_aktiv(self) -> bool:
        """Leckalarm aktiv (bis zum Quittieren)?"""
        return self.nachfuellen.leck_aktiv

    def leck_schaltet_aus(self, geraet: str) -> bool:
        """Soll das Gerät wegen eines aktiven Leckalarms aus sein?"""
        return self.nachfuellen.leck_aktiv and geraet in self.nachfuellen.leck_ausschalten

    @property
    def wartung_aktiv(self) -> bool:
        """Wartung (Wasserwechsel) läuft?"""
        return self.temperatur.wartung_aktiv

    def zeit(self, schluessel: str) -> time:
        """Gespeicherte Uhrzeit."""
        return zeit_aus_text(self.zeiten.get(schluessel), zeit_aus_text(ZEITEN_STANDARD[schluessel], time(12)))

    # ------------------------------------------------------------------ Laden und Starten

    async def async_laden(self) -> None:
        """Gespeicherten Zustand laden."""
        daten = await self._speicher.async_load() or {}
        for schluessel, wert in (daten.get("einstellungen") or {}).items():
            if schluessel in self.einstellungen and als_zahl(wert) is not None:
                self.einstellungen[schluessel] = float(wert)
        for schluessel, wert in (daten.get("zeiten") or {}).items():
            if schluessel in self.zeiten and isinstance(wert, str):
                self.zeiten[schluessel] = wert
        for schluessel, wert in (daten.get("schalter") or {}).items():
            if schluessel in self.schalter:
                self.schalter[schluessel] = bool(wert)
        if "plaene" in daten:
            for schluessel, wert in (daten.get("plaene") or {}).items():
                if schluessel in self.plaene and isinstance(wert, str):
                    self.plaene[schluessel] = wert
        elif "zeiten" in daten:
            self._plaene_uebernehmen()
        if "einstellungen" not in daten:
            await self._erstbelegung()
        self.untergeraete = {b for b in daten.get("untergeraete") or [] if b in BEREICHE}
        await self._async_datumsformat_ermitteln()
        for baustein in self.bausteine:
            name = type(baustein).__name__
            try:
                baustein.laden(daten.get(name) or {})
            except Exception:  # noqa: BLE001 – ein defekter Speicherstand darf nichts blockieren
                _LOGGER.warning("Gespeicherter Zustand von %s nicht lesbar", name, exc_info=True)

    async def _async_datumsformat_ermitteln(self) -> None:
        """Datumsformat aus dem Profil des Besitzers (Sprache, Datumsformat), sonst aus der Sprache von Home Assistant."""
        sprache = getattr(self.hass.config, "language", None)
        reihenfolge: str | None = None
        profil = await self._async_profil_sprache()
        if profil:
            sprache = profil.get("language") or sprache
            reihenfolge = profil.get("date_format")
        self.datumsformat = datumsformat(sprache, reihenfolge)

    async def _async_profil_sprache(self) -> dict[str, Any] | None:
        """Sprach- und Formateinstellungen aus dem Profil des Besitzers (nur lesen)."""
        try:
            besitzer = await self.hass.auth.async_get_owner()
            if besitzer is None:
                return None
            pfad = Path(self.hass.config.path(".storage", f"frontend.user_data_{besitzer.id}"))
            inhalt = await self.hass.async_add_executor_job(_json_lesen, pfad)
        except Exception:  # noqa: BLE001 – ohne Profil gilt die Sprache von Home Assistant
            return None
        daten = inhalt.get("data") if isinstance(inhalt, dict) else None
        profil = daten.get("language") if isinstance(daten, dict) else None
        return profil if isinstance(profil, dict) else None

    async def _erstbelegung(self) -> None:
        """Beim ersten Start den Strompreis aus dem Energie-Dashboard übernehmen."""
        from .config_flow import async_strompreis_aus_energie  # noqa: PLC0415

        _, preis = await async_strompreis_aus_energie(self.hass)
        if preis is not None:
            self.einstellungen["strompreis"] = round(preis, 4)

    def _plaene_uebernehmen(self) -> None:
        """Frühere Uhrzeiten (an, aus, eine Mittagspause) in die Pläne übernehmen."""
        z = self.zeiten
        if self.optionen.get(CONF_LICHT_ZEITQUELLE) != ZEITQUELLE_SONNE:
            pause = (z["licht_pause_von"], z["licht_pause_bis"])
            self.plaene[P_LICHT_WERKTAG] = plan_aus_zeiten(z["licht_an_werktag"], z["licht_aus_werktag"], *pause)
            self.plaene[P_LICHT_WOCHENENDE] = plan_aus_zeiten(z["licht_an_wochenende"], z["licht_aus_wochenende"], *pause)
        pause = (z["co2_pause_von"], z["co2_pause_bis"])
        self.plaene[P_CO2_WERKTAG] = plan_aus_zeiten(z["co2_an_werktag"], z["co2_aus_werktag"], *pause)
        self.plaene[P_CO2_WOCHENENDE] = plan_aus_zeiten(z["co2_an_wochenende"], z["co2_aus_wochenende"], *pause)

    def _daten(self) -> dict[str, Any]:
        daten: dict[str, Any] = {
            "einstellungen": dict(self.einstellungen),
            "plaene": dict(self.plaene),
            "zeiten": dict(self.zeiten),
            "schalter": dict(self.schalter),
            "untergeraete": sorted(self.untergeraete),
        }
        for baustein in self.bausteine:
            daten[type(baustein).__name__] = baustein.speichern()
        return daten

    @callback
    def speichern_spaeter(self) -> None:
        """Zustand verzögert speichern."""
        self._speicher.async_delay_save(self._daten, SPEICHER_VERZOEGERUNG_S)

    async def async_entfernen(self) -> None:
        """Gespeicherten Zustand löschen (Integration entfernt)."""
        await self._speicher.async_remove()

    def beobachtete_entitaeten(self) -> dict[str, str]:
        """Alle Entitäten, die irgendein Baustein beobachtet → Rolle."""
        alle: dict[str, str] = {}
        for baustein in self.bausteine:
            for entity_id, rolle in baustein.entitaeten().items():
                if entity_id:
                    alle.setdefault(entity_id, rolle)
        return alle

    @callback
    def async_starten(self) -> None:
        """Beobachter und Takt anmelden; geschaltet wird erst, wenn Home Assistant läuft."""
        ids = sorted(self.beobachtete_entitaeten())
        if ids:
            self._abmelden.append(
                async_track_state_change_event(self.hass, ids, self._zustand_geaendert)
            )
        self._abmelden.append(
            async_track_time_interval(self.hass, self._takt, timedelta(seconds=TAKT_S))
        )
        self._abmelden.append(async_at_started(self.hass, self._ha_gestartet))

    @callback
    def _ha_gestartet(self, _hass: HomeAssistant | None = None) -> None:
        self.bereit = True
        self.bereit_seit = self.utc()
        jetzt = self.utc()
        for baustein in self.bausteine:
            self._sicher(baustein.starten, jetzt)
        self.alle_aktualisieren()

    async def async_stoppen(self) -> None:
        """Abmelden und speichern."""
        while self._abmelden:
            self._abmelden.pop()()
        for baustein in self.bausteine:
            self._sicher(baustein.stoppen)
        await self._speicher.async_save(self._daten())

    def _sicher(self, funktion: Callable[..., Any], *argumente: Any) -> None:
        """Fehler eines Bausteins protokollieren statt alles anzuhalten."""
        try:
            funktion(*argumente)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Fehler in %s", getattr(funktion, "__qualname__", funktion))

    @callback
    def _zustand_geaendert(self, event: Event[EventStateChangedData]) -> None:
        daten = event.data
        entity_id = daten["entity_id"]
        jetzt = self.utc()
        for baustein in self.bausteine:
            self._sicher(baustein.geaendert, entity_id, daten.get("new_state"), daten.get("old_state"), jetzt)
        self.speichern_spaeter()

    @callback
    def _takt(self, jetzt: datetime | None = None) -> None:
        jetzt = self.utc()
        for baustein in self.bausteine:
            self._sicher(baustein.takt, jetzt)
        self.speichern_spaeter()

    # ------------------------------------------------------------------ Entitäten

    def zuhoerer_hinzufuegen(self, gruppe: str, zuhoerer: Callable[[], None]) -> Callable[[], None]:
        """Entität bei Änderungen ihrer Gruppe neu schreiben lassen."""
        self._zuhoerer[gruppe].append(zuhoerer)

        @callback
        def _entfernen() -> None:
            if zuhoerer in self._zuhoerer[gruppe]:
                self._zuhoerer[gruppe].remove(zuhoerer)

        return _entfernen

    @callback
    def aktualisieren(self, *gruppen: str) -> None:
        """Entitäten der Gruppen neu schreiben."""
        for gruppe in gruppen:
            for zuhoerer in list(self._zuhoerer.get(gruppe, ())):
                zuhoerer()

    @callback
    def alle_aktualisieren(self) -> None:
        """Alle Entitäten neu schreiben."""
        self.aktualisieren(*list(self._zuhoerer))

    @callback
    def registry_aufraeumen(self) -> None:
        """Entitäten entfernen, die es nach geänderten Einstellungen nicht mehr gibt."""
        registry = er.async_get(self.hass)
        for eintrag in er.async_entries_for_config_entry(registry, self.entry.entry_id):
            if eintrag.unique_id not in self.unique_ids:
                _LOGGER.debug("Entferne nicht mehr benötigte Entität %s", eintrag.entity_id)
                registry.async_remove(eintrag.entity_id)

    # ------------------------------------------------------------------ Einstellungen

    async def async_einstellung_setzen(self, schluessel: str, wert: float) -> None:
        """Zahl-Einstellung ändern (geprüft durch den zuständigen Baustein)."""
        self.temperatur.einstellung_pruefen(schluessel, float(wert))
        self.einstellungen[schluessel] = float(wert)
        self.speichern_spaeter()
        self.neu_bewerten()

    async def async_plan_setzen(self, schluessel: str, wert: str) -> None:
        """Licht- oder CO2-Plan ändern (Text wird geprüft und einheitlich geschrieben)."""
        try:
            abschnitte = plan_lesen(wert)
        except PlanFehler as err:
            raise self.fehler("plan_ungueltig", teil=err.args[0] if err.args else wert) from err
        self.plaene[schluessel] = plan_text(abschnitte)
        self.speichern_spaeter()
        self.aktualisieren("plaene")
        self.neu_bewerten()

    async def async_schalter_setzen(self, schluessel: str, an: bool) -> None:
        """Automatik-Schalter ändern."""
        self.schalter[schluessel] = an
        self.speichern_spaeter()
        self.neu_bewerten()

    @callback
    def neu_bewerten(self) -> None:
        """Alle Bausteine sofort neu entscheiden lassen."""
        self._takt()
        self.alle_aktualisieren()

    def fehler(self, schluessel: str, **platzhalter: Any) -> ServiceValidationError:
        """Übersetzbare Fehlermeldung für die Oberfläche."""
        return ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key=schluessel,
            translation_placeholders={k: str(v) for k, v in platzhalter.items()},
        )

    # ------------------------------------------------------------------ Schalten

    def _hintergrund(self, coro: Coroutine[Any, Any, Any], name: str) -> None:
        self.entry.async_create_background_task(self.hass, coro, name=f"{DOMAIN} {name}")

    @callback
    def hintergrund(self, coro: Coroutine[Any, Any, Any], name: str) -> None:
        """Aufgabe im Hintergrund starten (endet mit der Integration)."""
        self._hintergrund(coro, name)

    @callback
    def schalten(
        self,
        entity_id: str | None,
        an: bool,
        *,
        wiederholung: timedelta = SCHALT_WIEDERHOLUNG,
        erzwingen: bool = False,
    ) -> bool:
        """Steckdose/Schalter ein- oder ausschalten; ``True``, wenn ein Befehl rausging."""
        if not entity_id or not self.bereit:
            return False
        if not erzwingen and self.ist_an(entity_id) is an:
            return False
        if not self.verfuegbar(entity_id):
            return False
        jetzt = self.utc()
        letzter = self._befehle.get(entity_id)
        if not erzwingen and letzter and letzter[0] == an and jetzt - letzter[1] < wiederholung:
            return False
        self._befehle[entity_id] = (an, jetzt)
        self._hintergrund(
            self._async_dienst_aufrufen(
                "homeassistant", "turn_on" if an else "turn_off", {"entity_id": entity_id}, entity_id
            ),
            f"schalten {entity_id}",
        )
        return True

    @callback
    def schalten_gruppe(self, befehle: list[tuple[str | None, bool]]) -> None:
        """Mehrere Geräte nacheinander schalten – erst alle aus, dann alle ein."""
        jetzt = self.utc()
        offen: list[tuple[str, bool]] = []
        for entity_id, an in sorted(befehle, key=lambda b: b[1]):
            if not entity_id or self.ist_an(entity_id) is an or not self.verfuegbar(entity_id):
                continue
            letzter = self._befehle.get(entity_id)
            if letzter and letzter[0] == an and jetzt - letzter[1] < SCHALT_WIEDERHOLUNG:
                continue
            self._befehle[entity_id] = (an, jetzt)
            offen.append((entity_id, an))
        if offen and self.bereit:
            self._hintergrund(self._async_nacheinander(offen), "schalten")

    async def _async_nacheinander(self, befehle: list[tuple[str, bool]]) -> None:
        for entity_id, an in befehle:
            await self._async_dienst_aufrufen(
                "homeassistant", "turn_on" if an else "turn_off", {"entity_id": entity_id}, entity_id
            )

    @callback
    def licht_setzen(self, entity_id: str, prozent: float, *, uebergang: float | None = None) -> None:
        """Dimmbare Lampe auf Helligkeit (0 = aus) setzen."""
        if not self.bereit or not self.verfuegbar(entity_id):
            return
        if prozent <= 0:
            self.schalten(entity_id, False, erzwingen=True)
            return
        daten: dict[str, Any] = {"entity_id": entity_id, "brightness_pct": round(prozent)}
        zustand = self.zustand(entity_id)
        unterstuetzt = int((zustand.attributes.get("supported_features") or 0) if zustand else 0)
        if uebergang and unterstuetzt & 32:  # LightEntityFeature.TRANSITION
            daten["transition"] = uebergang
        self._befehle[entity_id] = (round(prozent), self.utc())
        self._hintergrund(
            self._async_dienst_aufrufen("light", "turn_on", daten, entity_id), f"licht {entity_id}"
        )

    @callback
    def licht_setzen_gruppe(self, befehle: list[tuple[str, float]], *, uebergang: float | None = None) -> None:
        """Mehrere dimmbare Lampen nacheinander setzen (0 = aus) – manche Steuerungen (Sunriser) vertragen
        nur eine Verbindung gleichzeitig."""
        if not self.bereit:
            return
        aufrufe: list[tuple[str, str, dict[str, Any], str]] = []
        jetzt = self.utc()
        for entity_id, prozent in befehle:
            if not self.verfuegbar(entity_id):
                continue
            if prozent <= 0:
                self._befehle[entity_id] = (False, jetzt)
                aufrufe.append(("homeassistant", "turn_off", {"entity_id": entity_id}, entity_id))
                continue
            daten: dict[str, Any] = {"entity_id": entity_id, "brightness_pct": round(prozent)}
            zustand = self.zustand(entity_id)
            unterstuetzt = int((zustand.attributes.get("supported_features") or 0) if zustand else 0)
            if uebergang and unterstuetzt & 32:  # LightEntityFeature.TRANSITION
                daten["transition"] = uebergang
            self._befehle[entity_id] = (round(prozent), jetzt)
            aufrufe.append(("light", "turn_on", daten, entity_id))
        if aufrufe:
            self._hintergrund(self._async_lampen_nacheinander(aufrufe), "licht")

    async def _async_lampen_nacheinander(self, aufrufe: list[tuple[str, str, dict[str, Any], str]]) -> None:
        async with self._sperren["lampen"]:
            for domain, dienst, daten, entity_id in aufrufe:
                await self._async_dienst_aufrufen(domain, dienst, daten, entity_id)

    @callback
    def dienst(self, domain: str, dienst: str, daten: dict[str, Any]) -> None:
        """Beliebige Aktion im Hintergrund ausführen."""
        self._hintergrund(self._async_dienst_aufrufen(domain, dienst, daten), f"{domain}.{dienst}")

    async def _async_dienst_aufrufen(
        self, domain: str, dienst: str, daten: dict[str, Any], sperre: str | None = None
    ) -> None:
        async def _aufrufen() -> None:
            try:
                async with asyncio.timeout(30):
                    await self.hass.services.async_call(domain, dienst, daten, blocking=True)
            except (HomeAssistantError, TimeoutError, ValueError) as err:
                _LOGGER.warning("Aktion %s.%s für %s fehlgeschlagen: %s", domain, dienst, daten.get("entity_id", ""), err)

        if sperre is None:
            await _aufrufen()
            return
        async with self._sperren[sperre]:
            await _aufrufen()

    # ------------------------------------------------------------------ Meldungen

    def t(self, schluessel: str, **werte: Any) -> str:
        """Text in der Sprache von Home Assistant."""
        return text(self.sprache, schluessel, **werte)

    @callback
    def melden(self, titel: str, nachricht: str) -> None:
        """Benachrichtigung an alle gewählten notify-Dienste."""
        for ziel in self.optionen.get(CONF_BENACHRICHTIGEN) or []:
            dienst = str(ziel).removeprefix("notify.")
            daten = {"title": f"{self.entry.title}: {titel}", "message": nachricht}
            self.dienst("notify", dienst, daten)

    @callback
    def logbuch(self, nachricht: str, schluessel: str = "status") -> None:
        """Eintrag im Logbuch von Home Assistant."""
        if "logbook" not in self.hass.config.components:
            return
        daten: dict[str, Any] = {"name": self.entry.title, "message": nachricht, "domain": DOMAIN}
        entity_id = er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{self.entry.entry_id}_{schluessel}"
        )
        if entity_id:
            daten["entity_id"] = entity_id
        self.dienst("logbook", "log", daten)

    @callback
    def ereignis(
        self,
        nachricht: str,
        *,
        stufe: int = logging.INFO,
        titel: str | None = None,
        melden: bool = False,
        logbuch: bool = True,
        schluessel: str = "status",
    ) -> None:
        """Protokoll, Logbuch und optional Benachrichtigung in einem."""
        _LOGGER.log(stufe, "%s: %s", self.entry.title, nachricht)
        if logbuch:
            self.logbuch(nachricht, schluessel)
        if melden and titel:
            self.melden(titel, nachricht)

    @callback
    def update_anfordern(self, entity_id: str) -> None:
        """Neuen Messwert anfordern (wirkt bei abfragenden Integrationen)."""
        self.dienst("homeassistant", "update_entity", {"entity_id": [entity_id]})


def _json_lesen(pfad: Path) -> Any:
    """JSON-Datei lesen (fehlt sie, ``None``)."""
    if not pfad.is_file():
        return None
    return json.loads(pfad.read_text(encoding="utf-8"))
