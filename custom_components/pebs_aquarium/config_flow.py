"""Einrichtung und Einstellungen der Aquarium-Automatik (Menü mit Seiten)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    ABSCHNITT_NAMEN,
    ABSCHNITTE,
    CO2,
    CO2_MODUS_LICHT,
    CO2_MODUS_ZEITPLAN,
    CONF_BENACHRICHTIGEN,
    CONF_CO2_MODUS,
    CONF_ERINNERUNG_UHRZEIT,
    CONF_FILTER_MATTEN,
    CONF_FILTERART,
    CONF_ERREICHBAR_MELDEN,
    CONF_ALARM_ABSTAND,
    CONF_AUSFALL_NACH,
    CONF_LECK_AUSSCHALTEN,
    CONF_LECK_SENSOREN,
    CONF_LICHT_DIMMBAR,
    CONF_LICHT_VERSATZ_AN,
    CONF_LICHT_VERSATZ_AUS,
    CONF_LICHT_UEBERTRAGEN,
    CONF_LICHT_WIEDERHOLEN,
    CONF_LICHT_ZEITQUELLE,
    CONF_LITER,
    CONF_MAX_ABWEICHUNG,
    CONF_MAX_SPRUNG,
    CONF_NF_FOERDERMENGE,
    CONF_NF_HOCH_BEI,
    CONF_NF_MAX_LAEUFE,
    CONF_NF_MAX_LAUFZEIT,
    CONF_NF_MAX_LITER,
    CONF_NF_MENGE,
    CONF_NF_NACHLAUF,
    CONF_NF_NIEDRIG_BEI,
    CONF_NF_PAUSE,
    CONF_NF_PUMPE,
    CONF_NF_SENSOR,
    CONF_NF_SENSOR_HOCH,
    CONF_NF_VERZOEGERUNG,
    CONF_NF_VORRAT,
    CONF_PH_SENSOR,
    CONF_PLAUSIBEL_MAX,
    CONF_PLAUSIBEL_MIN,
    CONF_PUMPE_STOERUNGEN,
    CONF_PUMPE_STUFE,
    CONF_PUMPE_WARNUNG_NACH,
    CONF_PUMPE_WIEDER_AN,
    CONF_RAUM_ABWEICHUNG,
    CONF_RAUMTEMPERATUR,
    CONF_SPERRZEIT,
    CONF_STROMPREIS_ENTITAET,
    CONF_GESAMT_ZAEHLER,
    CONF_TEMPERATUR,
    CONF_TEMPERATUR_2,
    CONF_VERALTET_NACH,
    CONF_VORWARNUNG_TAGE,
    CONF_WARTUNG_PUMPE_AUS,
    CONF_WERKTAG_SENSOR,
    DEFAULT_NAME,
    DOMAIN,
    DUENGER_FELDER,
    DUENGER_KANAELE,
    GERAETE,
    HEIZSTAB,
    KUEHLUNG,
    LECK_GERAETE,
    LICHT,
    FILTERARTEN,
    MAX_FILTERMATTEN,
    PUMPE,
    SEITEN,
    SENSOR_AN,
    SENSOR_AUS,
    STANDARDWERTE,
    ZEITQUELLE_SONNE,
    ZEITQUELLE_UHRZEIT,
    conf_duenger,
    conf_watt,
    conf_zaehler,
)

try:  # Ab Home Assistant 2025.8 lädt die Integration nach dem Speichern selbst neu.
    from homeassistant.config_entries import OptionsFlowWithReload as _OptionenBasis

    NEU_LADEN_EINGEBAUT = True
except ImportError:  # pragma: no cover – ältere Versionen
    from homeassistant.config_entries import OptionsFlow as _OptionenBasis  # type: ignore[assignment]

    NEU_LADEN_EINGEBAUT = False


#: Reihenfolge der Seiten im Menü (die Temperatur-Seite ist bei der Einrichtung die erste Seite).
#: Jede Seite ist eine Gruppe; darin Abschnitte Steuerung, Sensoren, Konfiguration (Dünger: je Kanal).
MENU_SEITEN: tuple[str, ...] = (
    "temperatur",
    "heizen",
    "kuehlen",
    "beleuchtung",
    "co2",
    "filterpumpe",
    "wartung",
    "duenger",
    "nachfuellen",
    "leckage",
    "system",
)
#: Schaltbare Geräte, die nicht doppelt vergeben werden dürfen.
STECKDOSEN: tuple[str, ...] = (*GERAETE, CONF_NF_PUMPE)
STECKDOSEN_DOMAINS = ["switch", "light", "input_boolean", "fan"]


# ----------------------------------------------------------------------
# Felder


def _entitaet(
    domain: str | list[str], *, klasse: str | list[str] | None = None, mehrere: bool = False
) -> selector.EntitySelector:
    filter_: dict[str, Any] | list[dict[str, Any]]
    if isinstance(klasse, list):
        filter_ = [{"domain": domain, "device_class": k} for k in klasse]
    else:
        filter_ = {"domain": domain}
        if klasse:
            filter_["device_class"] = klasse
    return selector.EntitySelector(
        selector.EntitySelectorConfig(filter=filter_, multiple=mehrere)  # type: ignore[typeddict-item]
    )


def _zahl(minimum: float, maximum: float, schritt: float, einheit: str | None = None) -> selector.NumberSelector:
    konfig: dict[str, Any] = {
        "min": minimum,
        "max": maximum,
        "step": schritt,
        "mode": selector.NumberSelectorMode.BOX,
    }
    if einheit:
        konfig["unit_of_measurement"] = einheit
    return selector.NumberSelector(selector.NumberSelectorConfig(**konfig))


def _auswahl(optionen: list[str], uebersetzung: str, *, mehrere: bool = False) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=optionen,
            translation_key=uebersetzung,
            multiple=mehrere,
            mode=selector.SelectSelectorMode.LIST if mehrere else selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _schalter() -> selector.BooleanSelector:
    return selector.BooleanSelector()


def _leer(wert: Any) -> bool:
    return wert is None or wert in ("", [])


def _optional(werte: Mapping[str, Any], schluessel: str) -> vol.Optional:
    """Optionales Feld mit Vorschlag (lässt sich wieder leeren)."""
    wert = werte.get(schluessel)
    if _leer(wert):
        return vol.Optional(schluessel)
    return vol.Optional(schluessel, description={"suggested_value": wert})


def _pflicht(werte: Mapping[str, Any], schluessel: str) -> vol.Required:
    """Pflichtfeld mit aktuellem Wert bzw. Standardwert."""
    wert = werte.get(schluessel, STANDARDWERTE.get(schluessel))
    if _leer(wert):
        return vol.Required(schluessel)
    return vol.Required(schluessel, default=wert)


def _geraet(werte: Mapping[str, Any], geraet: str) -> dict[vol.Marker, Any]:
    return {
        _optional(werte, geraet): _entitaet(STECKDOSEN_DOMAINS),
        _optional(werte, conf_zaehler(geraet)): _entitaet("sensor", klasse=["energy", "power"]),
        _pflicht(werte, conf_watt(geraet)): _zahl(0, 5000, 1, "W"),
    }


def _abschnitte(
    seite: str, felder: dict[vol.Marker, Any], *, eingeklappt: tuple[str, ...] = ()
) -> vol.Schema:
    """Felder einer Seite in die Abschnitte Steuerung, Sensoren und Konfiguration packen.

    Felder, die zu keinem Abschnitt gehören (der Name bei der Einrichtung), bleiben oben.
    """
    nach_name = {str(marker): (marker, wert) for marker, wert in felder.items()}
    alle = {f for teil in ABSCHNITTE[seite].values() for f in teil}
    ergebnis: dict[vol.Marker, Any] = {m: w for name, (m, w) in nach_name.items() if name not in alle}
    for abschnitt, namen in ABSCHNITTE[seite].items():
        innen = {nach_name[n][0]: nach_name[n][1] for n in namen if n in nach_name}
        if innen:
            ergebnis[vol.Required(abschnitt)] = section(vol.Schema(innen), {"collapsed": abschnitt in eingeklappt})
    return vol.Schema(ergebnis)


def schema_temperatur(hass: HomeAssistant, w: Mapping[str, Any], mit_name: bool = False) -> vol.Schema:
    """Seite Temperatur: Sensoren, Becken, Plausibilität und Sicherheit."""
    felder: dict[vol.Marker, Any] = {}
    if mit_name:
        felder[vol.Required(CONF_NAME, default=w.get(CONF_NAME) or DEFAULT_NAME)] = selector.TextSelector()
    if _leer(w.get(CONF_TEMPERATUR)):
        felder[vol.Required(CONF_TEMPERATUR)] = _entitaet("sensor", klasse="temperature")
    else:
        felder[vol.Required(CONF_TEMPERATUR, default=w[CONF_TEMPERATUR])] = _entitaet("sensor", klasse="temperature")
    felder[_optional(w, CONF_TEMPERATUR_2)] = _entitaet("sensor", klasse="temperature")
    felder[_optional(w, CONF_RAUMTEMPERATUR)] = _entitaet("sensor", klasse="temperature")
    felder[_pflicht(w, CONF_LITER)] = _zahl(0, 10000, 1, "L")
    felder[_pflicht(w, CONF_SPERRZEIT)] = _zahl(0, 240, 1, "min")
    felder[_pflicht(w, CONF_ALARM_ABSTAND)] = _zahl(0.2, 10, 0.1, "K")
    felder[_pflicht(w, CONF_PLAUSIBEL_MIN)] = _zahl(0, 40, 0.5, "°C")
    felder[_pflicht(w, CONF_PLAUSIBEL_MAX)] = _zahl(10, 50, 0.5, "°C")
    felder[_pflicht(w, CONF_MAX_SPRUNG)] = _zahl(0.3, 10, 0.1, "K")
    felder[_pflicht(w, CONF_AUSFALL_NACH)] = _zahl(0, 60, 0.5, "min")
    felder[_pflicht(w, CONF_VERALTET_NACH)] = _zahl(0, 48, 0.5, "h")
    felder[_pflicht(w, CONF_MAX_ABWEICHUNG)] = _zahl(0.2, 10, 0.1, "K")
    felder[_pflicht(w, CONF_RAUM_ABWEICHUNG)] = _zahl(0, 30, 0.5, "K")
    # Bei der Einrichtung reicht der Sensor – die Konfiguration ist zugeklappt (alles hat Standardwerte).
    return _abschnitte("temperatur", felder, eingeklappt=("konfiguration",) if mit_name else ())


def schema_heizen(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Heizen."""
    return _abschnitte("heizen", _geraet(w, HEIZSTAB))


def schema_kuehlen(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Kühlen."""
    return _abschnitte("kuehlen", _geraet(w, KUEHLUNG))


def schema_beleuchtung(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Beleuchtung und Lichtplanung."""
    return _abschnitte(
        "beleuchtung",
        {
            **_geraet(w, LICHT),
            _optional(w, CONF_LICHT_DIMMBAR): _entitaet("light", mehrere=True),
            _pflicht(w, CONF_LICHT_ZEITQUELLE): _auswahl([ZEITQUELLE_UHRZEIT, ZEITQUELLE_SONNE], "zeitquelle"),
            _pflicht(w, CONF_LICHT_VERSATZ_AN): _zahl(-240, 240, 5, "min"),
            _pflicht(w, CONF_LICHT_VERSATZ_AUS): _zahl(-240, 240, 5, "min"),
            _pflicht(w, CONF_LICHT_UEBERTRAGEN): _schalter(),
            _pflicht(w, CONF_LICHT_WIEDERHOLEN): _zahl(0, 55, 5, "s"),
            _optional(w, CONF_WERKTAG_SENSOR): _entitaet("binary_sensor"),
        },
    )


def schema_co2(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite CO2."""
    return _abschnitte(
        "co2",
        {
            **_geraet(w, CO2),
            _pflicht(w, CONF_CO2_MODUS): _auswahl([CO2_MODUS_LICHT, CO2_MODUS_ZEITPLAN], "co2_modus"),
            _optional(w, CONF_PH_SENSOR): _entitaet("sensor"),
        },
    )


def schema_filterpumpe(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Filter und Pumpe."""
    return _abschnitte(
        "filterpumpe",
        {
            _pflicht(w, CONF_FILTERART): _auswahl(list(FILTERARTEN), "filterart"),
            **_geraet(w, PUMPE),
            _optional(w, CONF_PUMPE_STUFE): _entitaet(["number", "input_number"]),
            _optional(w, CONF_PUMPE_STOERUNGEN): _entitaet("binary_sensor", mehrere=True),
            _pflicht(w, CONF_PUMPE_WARNUNG_NACH): _zahl(0, 1440, 1, "min"),
            _pflicht(w, CONF_PUMPE_WIEDER_AN): _schalter(),
        },
    )


def schema_wartung(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Wartung: Filterreinigung reihum, Pumpe bei Wartung, Erinnerungen."""
    return _abschnitte(
        "wartung",
        {
            _pflicht(w, CONF_FILTER_MATTEN): _zahl(1, MAX_FILTERMATTEN, 1),
            _pflicht(w, CONF_WARTUNG_PUMPE_AUS): _schalter(),
            _pflicht(w, CONF_ERINNERUNG_UHRZEIT): selector.TimeSelector(),
            _pflicht(w, CONF_VORWARNUNG_TAGE): _zahl(0, 30, 1, "d"),
        },
    )


def schema_nachfuellen(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Nachfüllautomatik."""
    zustand = [SENSOR_AN, SENSOR_AUS]
    return _abschnitte(
        "nachfuellen",
        {
            _optional(w, CONF_NF_PUMPE): _entitaet(["switch", "input_boolean"]),
            _optional(w, CONF_NF_SENSOR): _entitaet("binary_sensor"),
            _pflicht(w, CONF_NF_NIEDRIG_BEI): _auswahl(zustand, "sensorzustand"),
            _optional(w, CONF_NF_SENSOR_HOCH): _entitaet("binary_sensor"),
            _pflicht(w, CONF_NF_HOCH_BEI): _auswahl(zustand, "sensorzustand"),
            _pflicht(w, CONF_NF_FOERDERMENGE): _zahl(0, 2000, 0.1, "L/h"),
            _pflicht(w, CONF_NF_MENGE): _zahl(0, 100, 0.05, "L"),
            _pflicht(w, CONF_NF_MAX_LAUFZEIT): _zahl(1, 3600, 1, "s"),
            _pflicht(w, CONF_NF_VERZOEGERUNG): _zahl(0, 3600, 1, "s"),
            _pflicht(w, CONF_NF_NACHLAUF): _zahl(0, 600, 1, "s"),
            _pflicht(w, CONF_NF_PAUSE): _zahl(0, 1440, 1, "min"),
            _pflicht(w, CONF_NF_MAX_LAEUFE): _zahl(0, 100, 1),
            _pflicht(w, CONF_NF_MAX_LITER): _zahl(0, 200, 0.1, "L"),
            _pflicht(w, CONF_NF_VORRAT): _zahl(0, 500, 0.5, "L"),
        },
    )


def schema_leckage(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Leckage."""
    return _abschnitte(
        "leckage",
        {
            _optional(w, CONF_LECK_SENSOREN): _entitaet("binary_sensor", mehrere=True),
            vol.Optional(
                CONF_LECK_AUSSCHALTEN, default=list(w.get(CONF_LECK_AUSSCHALTEN) or [])
            ): _auswahl(list(LECK_GERAETE), "geraete", mehrere=True),
        },
    )


def schema_duenger(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite Düngung: je Kanal ein aufklappbarer Abschnitt."""
    felder: dict[vol.Marker, Any] = {}
    for kanal in DUENGER_KANAELE:
        werte = {feld: w.get(conf_duenger(kanal, feld)) for feld in DUENGER_FELDER}
        standard = {
            "behaelter": STANDARDWERTE[conf_duenger(kanal, "behaelter")],
            "warnung": STANDARDWERTE[conf_duenger(kanal, "warnung")],
        }
        innen = vol.Schema(
            {
                _optional(werte, "name"): selector.TextSelector(),
                _optional(werte, "rest"): _entitaet("sensor"),
                _optional(werte, "menge"): _entitaet("sensor"),
                vol.Required("behaelter", default=werte["behaelter"] if werte["behaelter"] is not None else standard["behaelter"]): _zahl(0, 10000, 10, "mL"),
                vol.Required("warnung", default=werte["warnung"] if werte["warnung"] is not None else standard["warnung"]): _zahl(0, 100, 1, "%"),
            }
        )
        belegt = any(not _leer(werte[f]) for f in ("name", "rest", "menge"))
        felder[vol.Required(f"kanal_{kanal}")] = section(innen, {"collapsed": not belegt})
    return vol.Schema(felder)


def _notify_auswahl(hass: HomeAssistant, gewaehlt: list[str]) -> list[selector.SelectOptionDict]:
    """Benachrichtigungsdienste (notify.*) zur Auswahl anbieten."""
    dienste = hass.services.async_services().get("notify", {})
    werte = [f"notify.{name}" for name in sorted(dienste) if name != "send_message"]
    werte.extend(wert for wert in gewaehlt if wert not in werte)
    return [selector.SelectOptionDict(value=wert, label=wert.removeprefix("notify.")) for wert in werte]


def schema_system(hass: HomeAssistant, w: Mapping[str, Any]) -> vol.Schema:
    """Seite System: Strompreis, Zähler des ganzen Aquariums, Benachrichtigung, Erreichbarkeit."""
    felder: dict[vol.Marker, Any] = {
        _optional(w, CONF_GESAMT_ZAEHLER): _entitaet("sensor", klasse=["energy", "power"]),
        _optional(w, CONF_STROMPREIS_ENTITAET): _entitaet(["sensor", "input_number", "number"]),
    }
    gewaehlt = list(w.get(CONF_BENACHRICHTIGEN) or [])
    if auswahl := _notify_auswahl(hass, gewaehlt):
        felder[vol.Optional(CONF_BENACHRICHTIGEN, default=gewaehlt)] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=auswahl, multiple=True, mode=selector.SelectSelectorMode.DROPDOWN, sort=True
            )
        )
    felder[_pflicht(w, CONF_ERREICHBAR_MELDEN)] = _zahl(0, 1440, 1, "min")
    return _abschnitte("system", felder)


SCHEMAS = {
    "temperatur": schema_temperatur,
    "heizen": schema_heizen,
    "kuehlen": schema_kuehlen,
    "beleuchtung": schema_beleuchtung,
    "co2": schema_co2,
    "filterpumpe": schema_filterpumpe,
    "wartung": schema_wartung,
    "duenger": schema_duenger,
    "nachfuellen": schema_nachfuellen,
    "leckage": schema_leckage,
    "system": schema_system,
}


# ----------------------------------------------------------------------
# Prüfungen


def entfalten(seite: str, eingabe: Mapping[str, Any]) -> dict[str, Any]:
    """Abschnitte in flache Optionen umwandeln (Dünger: je Kanal; sonst Steuerung, Sensoren, Konfiguration)."""
    flach: dict[str, Any] = {}
    if seite == "duenger":
        for kanal in DUENGER_KANAELE:
            teil = eingabe.get(f"kanal_{kanal}") or {}
            for feld in DUENGER_FELDER:
                if feld in teil:
                    flach[conf_duenger(kanal, feld)] = teil[feld]
        return flach
    for schluessel, wert in eingabe.items():
        if schluessel in ABSCHNITT_NAMEN and isinstance(wert, Mapping):
            flach.update(wert)
        else:
            flach[schluessel] = wert
    return flach


def fehler_anzeigen(seite: str, fehler: Mapping[str, str]) -> dict[str, str]:
    """Fehler eines Feldes am Abschnitt melden, in dem es steht – Home Assistant zeigt sie dort an."""
    ergebnis: dict[str, str] = {}
    for feld, code in fehler.items():
        abschnitt = next((a for a, felder in ABSCHNITTE.get(seite, {}).items() if feld in felder), feld)
        ergebnis.setdefault(abschnitt, code)
    return ergebnis


def pruefen(
    hass: HomeAssistant,
    seite: str,
    eingabe: Mapping[str, Any],
    optionen: Mapping[str, Any],
    eigener_eintrag: str | None,
) -> dict[str, str]:
    """Eingaben einer Seite gegen die übrigen Einstellungen prüfen."""
    fehler: dict[str, str] = {}
    felder = SEITEN[seite]
    neu = {k: v for k, v in optionen.items() if k not in felder}
    neu.update({k: v for k, v in eingabe.items() if not _leer(v)})

    if seite == "temperatur":
        haupt = neu.get(CONF_TEMPERATUR)
        for feld in (CONF_TEMPERATUR_2, CONF_RAUMTEMPERATUR):
            if haupt and neu.get(feld) == haupt:
                fehler[feld] = "gleicher_sensor"
        if neu.get(CONF_TEMPERATUR_2) and neu.get(CONF_TEMPERATUR_2) == neu.get(CONF_RAUMTEMPERATUR):
            fehler[CONF_RAUMTEMPERATUR] = "gleicher_sensor"

    # Jede Steckdose nur einmal – auch nicht in einem anderen Aquarium.
    belegt: dict[str, str] = {}
    for feld in STECKDOSEN:
        eid = neu.get(feld)
        if not eid:
            continue
        if eid in belegt and feld in felder:
            fehler[feld] = "gleiche_steckdose"
        elif eid in belegt and belegt[eid] in felder:
            fehler[belegt[eid]] = "gleiche_steckdose"
        belegt.setdefault(eid, feld)
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.entry_id == eigener_eintrag:
            continue
        fremd = {eintrag.options.get(feld) for feld in STECKDOSEN} - {None, ""}
        for feld in felder:
            if feld in STECKDOSEN and neu.get(feld) in fremd:
                fehler[feld] = "schon_verwendet"

    zaehler: dict[str, str] = {}
    for feld in (*(conf_zaehler(g) for g in GERAETE), CONF_GESAMT_ZAEHLER):
        eid = neu.get(feld)
        if not eid:
            continue
        if eid in zaehler and (feld in felder or zaehler[eid] in felder):
            fehler[feld if feld in felder else zaehler[eid]] = "gleicher_zaehler"
        zaehler.setdefault(eid, feld)

    if seite == "nachfuellen":
        if neu.get(CONF_NF_PUMPE) and not neu.get(CONF_NF_SENSOR):
            fehler[CONF_NF_SENSOR] = "sensor_fehlt"
        if neu.get(CONF_NF_SENSOR) and neu.get(CONF_NF_SENSOR) == neu.get(CONF_NF_SENSOR_HOCH):
            fehler[CONF_NF_SENSOR_HOCH] = "gleicher_sensor"

    if seite == "temperatur" and CONF_PLAUSIBEL_MIN in neu and CONF_PLAUSIBEL_MAX in neu:
        if float(neu[CONF_PLAUSIBEL_MIN]) + 5 > float(neu[CONF_PLAUSIBEL_MAX]):
            fehler[CONF_PLAUSIBEL_MAX] = "bereich_ungueltig"
    return fehler


def uebernehmen(ziel: dict[str, Any], eingabe: Mapping[str, Any], felder: tuple[str, ...]) -> None:
    """Eingaben übernehmen; geleerte optionale Felder werden entfernt."""
    for feld in felder:
        wert = eingabe.get(feld)
        if _leer(wert) and feld != CONF_LECK_AUSSCHALTEN:
            ziel.pop(feld, None)
        else:
            ziel[feld] = wert if wert is not None else []


async def async_strompreis_aus_energie(hass: HomeAssistant) -> tuple[str | None, float | None]:
    """Strompreis aus dem Energie-Dashboard: (Preis-Entität, fester Preis)."""
    try:
        from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

        manager = await async_get_manager(hass)
        daten = manager.data or {}
    except Exception:  # noqa: BLE001 – Energie-Dashboard nicht eingerichtet
        return None, None
    for quelle in daten.get("energy_sources") or []:
        if quelle.get("type") != "grid":
            continue
        kandidaten = [quelle, *(quelle.get("flow_from") or [])]
        for kandidat in kandidaten:
            entitaet = kandidat.get("entity_energy_price")
            zahl = kandidat.get("number_energy_price")
            if entitaet or zahl is not None:
                preis: float | None = None
                if zahl is not None:
                    preis = float(zahl)
                elif entitaet and (zustand := hass.states.get(entitaet)) is not None:
                    from .hilfen import preis_in_eur_kwh  # noqa: PLC0415

                    preis = preis_in_eur_kwh(zustand.state, zustand.attributes.get("unit_of_measurement"))
                return entitaet, preis
    return None, None


# ----------------------------------------------------------------------
# Flows


class _Seiten:
    """Gemeinsame Seitenlogik für Einrichtung und Einstellungen."""

    hass: HomeAssistant
    _optionen: dict[str, Any]

    def _eigener_eintrag(self) -> str | None:
        return None

    async def _zurueck(self) -> ConfigFlowResult:
        raise NotImplementedError

    async def _seite(self, seite: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        werte: dict[str, Any] = {**STANDARDWERTE, **self._optionen}
        if seite == "system" and not self._optionen.get(CONF_STROMPREIS_ENTITAET) and CONF_BENACHRICHTIGEN not in self._optionen:
            entitaet, _ = await async_strompreis_aus_energie(self.hass)
            if entitaet:
                werte[CONF_STROMPREIS_ENTITAET] = entitaet
        if user_input is not None:
            eingabe = entfalten(seite, user_input)
            fehler = pruefen(self.hass, seite, eingabe, self._optionen, self._eigener_eintrag())
            if not fehler:
                uebernehmen(self._optionen, eingabe, SEITEN[seite])
                return await self._zurueck()
            werte.update(eingabe)
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id=seite,
            data_schema=SCHEMAS[seite](self.hass, werte),
            errors=fehler_anzeigen(seite, fehler),
        )

    async def async_step_temperatur(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Temperatur."""
        return await self._seite("temperatur", user_input)

    async def async_step_heizen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Heizen."""
        return await self._seite("heizen", user_input)

    async def async_step_kuehlen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kühlen."""
        return await self._seite("kuehlen", user_input)

    async def async_step_beleuchtung(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Beleuchtung."""
        return await self._seite("beleuchtung", user_input)

    async def async_step_co2(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """CO2."""
        return await self._seite("co2", user_input)

    async def async_step_filterpumpe(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Filter und Pumpe."""
        return await self._seite("filterpumpe", user_input)

    async def async_step_wartung(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wartung."""
        return await self._seite("wartung", user_input)

    async def async_step_duenger(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Düngung."""
        return await self._seite("duenger", user_input)

    async def async_step_nachfuellen(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Nachfüllautomatik."""
        return await self._seite("nachfuellen", user_input)

    async def async_step_leckage(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Leckage."""
        return await self._seite("leckage", user_input)

    async def async_step_system(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """System: Strompreis, Benachrichtigung, Erreichbarkeit."""
        return await self._seite("system", user_input)


class AquariumConfigFlow(_Seiten, ConfigFlow, domain=DOMAIN):
    """Neues Aquarium einrichten."""

    VERSION = 1

    def __init__(self) -> None:
        """Eingaben sammeln."""
        self._optionen = {}
        self._name = DEFAULT_NAME

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> AquariumOptionsFlow:
        """Einstellungen später ändern."""
        return AquariumOptionsFlow()

    async def _zurueck(self) -> ConfigFlowResult:
        return await self.async_step_menu()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Erste Seite: Name und Wassertemperatur."""
        fehler: dict[str, str] = {}
        werte: dict[str, Any] = {**STANDARDWERTE}
        if user_input is not None:
            eingabe = entfalten("temperatur", user_input)
            fehler = pruefen(self.hass, "temperatur", eingabe, self._optionen, None)
            if not fehler:
                self._name = str(eingabe.get(CONF_NAME) or DEFAULT_NAME).strip() or DEFAULT_NAME
                uebernehmen(self._optionen, eingabe, SEITEN["temperatur"])
                return await self.async_step_menu()
            werte.update(eingabe)
        return self.async_show_form(
            step_id="user",
            data_schema=schema_temperatur(self.hass, werte, mit_name=True),
            errors=fehler_anzeigen("temperatur", fehler),
        )

    async def async_step_menu(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Weitere Seiten oder fertig."""
        return self.async_show_menu(
            step_id="menu", menu_options=[*(s for s in MENU_SEITEN if s != "temperatur"), "fertig"]
        )

    async def async_step_fertig(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Einrichtung abschließen."""
        return self.async_create_entry(title=self._name, data={}, options=self._optionen)


class AquariumOptionsFlow(_Seiten, _OptionenBasis):
    """Einstellungen eines Aquariums ändern."""

    def __init__(self) -> None:
        """Änderungen sammeln."""
        self._optionen_cache: dict[str, Any] | None = None

    @property
    def _optionen(self) -> dict[str, Any]:  # type: ignore[override]
        if self._optionen_cache is None:
            self._optionen_cache = dict(self.config_entry.options)
        return self._optionen_cache

    def _eigener_eintrag(self) -> str | None:
        return self.config_entry.entry_id

    async def _zurueck(self) -> ConfigFlowResult:
        return await self.async_step_init()

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menü."""
        return self.async_show_menu(step_id="init", menu_options=[*MENU_SEITEN, "speichern"])

    async def async_step_speichern(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Alles speichern (die Integration lädt neu)."""
        return self.async_create_entry(title="", data=dict(self._optionen))
