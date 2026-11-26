"""Dashboard „Aquarium“ für die peBs Aquarium-Automatik erzeugen.

Schreibt ``werkzeuge/dashboard_patch.json`` (JSON-Patch für das Dashboard
``dashboard-aquarium``) und ``werkzeuge/dashboard_ansichten.json`` (nur die
neuen Ansichten, z. B. zum Einfügen in ein anderes Dashboard).

Karten für Teile, die (noch) nicht eingerichtet sind, haben eine
Sichtbarkeitsbedingung: Sie erscheinen von selbst, sobald die Entität existiert.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

P = "aquarium"  # Präfix der Entitäten (Name des Aquariums)


def e(domain: str, key: str) -> str:
    return f"{domain}.{P}_{key}"


def da(entity: str) -> dict[str, Any]:
    """Sichtbar, sobald es die Entität gibt (fehlende gelten als „unavailable“)."""
    return {"condition": "state", "entity": entity, "state_not": "unavailable"}


def fehlt(entity: str) -> dict[str, Any]:
    return {"condition": "state", "entity": entity, "state": "unavailable"}


def an(entity: str) -> dict[str, Any]:
    return {"condition": "state", "entity": entity, "state": "on"}


def irgendeins(*entities: str) -> dict[str, Any]:
    return {"condition": "or", "conditions": [da(x) for x in entities]}


def kopf(text: str, icon: str, badges: list[dict[str, Any]] | None = None, stil: str = "title") -> dict[str, Any]:
    karte: dict[str, Any] = {"type": "heading", "heading": text, "icon": icon}
    if stil != "title":
        karte["heading_style"] = stil
    if badges:
        karte["badges"] = badges
    return karte


def alarm_badge(entity: str, name: str, farbe: str = "red") -> dict[str, Any]:
    return {
        "type": "entity",
        "entity": entity,
        "name": name,
        "show_name": True,
        "show_state": False,
        "show_icon": True,
        "color": farbe,
        "visibility": [an(entity)],
    }


def kachel(
    entity: str,
    name: str,
    breite: int | str = 6,
    *,
    icon: str | None = None,
    features: list[dict[str, Any]] | None = None,
    sichtbar: list[dict[str, Any]] | None = None,
    tap: dict[str, Any] | None = None,
    inhalt: list[str] | None = None,
) -> dict[str, Any]:
    karte: dict[str, Any] = {"type": "tile", "entity": entity, "name": name}
    if breite != 6:  # Kacheln sind von sich aus 6 Spalten breit
        karte["grid_options"] = {"columns": breite}
    if icon:
        karte["icon"] = icon
    if features:
        karte["features"] = features
    if sichtbar:
        karte["visibility"] = sichtbar
    if tap:
        karte["tap_action"] = tap
    if inhalt:
        karte["state_content"] = inhalt
    return karte


def taste(entity: str, name: str, frage: str, breite: int | str = 6, *, icon: str | None = None,
          sichtbar: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Kachel für eine Taste – drücken mit Rückfrage."""
    aktion = {
        "action": "perform-action",
        "perform_action": "button.press",
        "target": {"entity_id": entity},
        "confirmation": {"text": frage},
    }
    karte = kachel(entity, name, breite, icon=icon, sichtbar=sichtbar, tap=aktion, inhalt=["last_changed"])
    karte["icon_tap_action"] = aktion
    return karte


def zahl(entity: str, name: str, breite: int | str = 12, stil: str = "buttons", *,
         sichtbar: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return kachel(entity, name, breite, features=[{"type": "numeric-input", "style": stil}], sichtbar=sichtbar)


def hinweis(text: str, sichtbar: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "markdown", "content": text, "visibility": sichtbar, "grid_options": {"columns": "full"}}


def abschnitt(karten: list[dict[str, Any]], sichtbar: list[dict[str, Any]] | None = None,
              spalten: int | None = None) -> dict[str, Any]:
    a: dict[str, Any] = {"type": "grid", "cards": karten}
    if sichtbar:
        a["visibility"] = sichtbar
    if spalten:
        a["column_span"] = spalten
    return a


def ansicht(titel: str, pfad: str, icon: str, abschnitte: list[dict[str, Any]]) -> dict[str, Any]:
    return {"title": titel, "path": pfad, "icon": icon, "type": "sections", "max_columns": 3, "sections": abschnitte}


# ---------------------------------------------------------------------------- Entitäten

WASSER = e("sensor", "wassertemperatur")
STATUS = e("sensor", "status")
T_MIN = e("number", "mindesttemperatur")
T_MAX = e("number", "hoechsttemperatur")
PUMPE = e("switch", "filterpumpe")
CO2 = e("switch", "co2")
FUTTER = e("switch", "futterpause")
WARTUNG = e("switch", "wartung")
FILTER = e("sensor", "filterreinigung")
HEIZ_MODUS = e("select", "heizstab_modus")
KUEHL_MODUS = e("select", "kuehlung_modus")
JEBAO = "aquarium_jebao2026_01_03"
S18_LEISTUNG = "sensor.aquarium_s18_aquarium_leistung"
S18_VERBRAUCH = "sensor.aquarium_s18_aquarium_consumption"

ALARME = [
    alarm_badge(e("binary_sensor", "temperaturalarm"), "Temperatur"),
    alarm_badge(e("binary_sensor", "sensorstoerung"), "Sensor"),
    alarm_badge(e("binary_sensor", "leckage"), "Leck"),
    alarm_badge(e("binary_sensor", "nicht_erreichbar"), "Offline", "orange"),
    alarm_badge(e("binary_sensor", "filterpumpe_stoerung"), "Pumpe"),
    alarm_badge(e("binary_sensor", "filterreinigung_faellig"), "Filter", "amber"),
    alarm_badge(e("binary_sensor", "wasserstand_niedrig"), "Wasserstand", "amber"),
]

GERAETE = {
    "heizstab": "Heizstab",
    "kuehlung": "Kühlung",
    "beleuchtung": "Licht",
    "filterpumpe": "Filterpumpe",
    "co2": "CO2",
}


# ---------------------------------------------------------------------------- Übersicht (neuer Abschnitt)

def uebersicht_abschnitt() -> dict[str, Any]:
    return abschnitt([
        kopf("Aquarium-Automatik", "mdi:fishbowl-outline", ALARME),
        kachel(WASSER, "Wasser", 6, features=[{"type": "trend-graph", "hours_to_show": 24}]),
        kachel(STATUS, "Status", 6, icon="mdi:list-status"),
        kachel(HEIZ_MODUS, "Heizstab", 6, features=[{"type": "select-options"}], sichtbar=[da(HEIZ_MODUS)]),
        kachel(KUEHL_MODUS, "Kühlung", 6, features=[{"type": "select-options"}], sichtbar=[da(KUEHL_MODUS)]),
        kachel(PUMPE, "Filterpumpe", 6),
        kachel(CO2, "CO2", 6),
        kachel(e("switch", "beleuchtung"), "Licht", 6, sichtbar=[da(e("switch", "beleuchtung"))]),
        kachel(FUTTER, "Futterpause", 6, icon="mdi:food-drumstick"),
        kachel(WARTUNG, "Wartung", 6, icon="mdi:wrench"),
        kachel(FILTER, "Filter reinigen", 6, icon="mdi:air-filter"),
        kachel(e("sensor", "gesamt_kosten_monat"), "Strom Monat", 6, sichtbar=[da(e("sensor", "gesamt_kosten_monat"))]),
    ])


# ---------------------------------------------------------------------------- Temperatur

def ansicht_temperatur() -> dict[str, Any]:
    keine_regelung = [fehlt(HEIZ_MODUS), fehlt(KUEHL_MODUS)]
    verlauf = abschnitt([
        kopf("Wassertemperatur", "mdi:thermometer-water"),
        kachel(WASSER, "Wasser", 6),
        kachel(STATUS, "Status", 6, icon="mdi:list-status"),
        kachel(e("sensor", "aufheizprognose"), "Ziel erreicht", 6, sichtbar=[da(e("sensor", "aufheizprognose"))]),
        kachel(e("sensor", "aufheizrate"), "Aufheizrate", 6, sichtbar=[da(e("sensor", "aufheizrate"))]),
        {
            "type": "history-graph",
            "title": "Letzte 48 Stunden",
            "hours_to_show": 48,
            "entities": [
                {"entity": WASSER, "name": "Wasser"},
                {"entity": T_MIN, "name": "Min"},
                {"entity": T_MAX, "name": "Max"},
            ],
            "grid_options": {"columns": "full", "rows": 5},
        },
        {
            "type": "statistics-graph",
            "title": "Tageswerte (30 Tage)",
            "entities": [{"entity": WASSER, "name": "Wasser"}],
            "stat_types": ["min", "mean", "max"],
            "period": "day",
            "days_to_show": 30,
            "chart_type": "line",
            "grid_options": {"columns": "full", "rows": 5},
        },
    ])
    regelung = abschnitt([
        kopf("Regelung", "mdi:tune-vertical"),
        zahl(T_MIN, "Mindesttemperatur"),
        zahl(T_MAX, "Höchsttemperatur"),
        kachel(HEIZ_MODUS, "Heizstab", "full", features=[{"type": "select-options"}], sichtbar=[da(HEIZ_MODUS)]),
        kachel(KUEHL_MODUS, "Kühlung", "full", features=[{"type": "select-options"}], sichtbar=[da(KUEHL_MODUS)]),
        kachel(e("binary_sensor", "heizstab_laeuft"), "Heizt", 6, sichtbar=[da(e("binary_sensor", "heizstab_laeuft"))]),
        kachel(e("binary_sensor", "kuehlung_laeuft"), "Kühlt", 6, sichtbar=[da(e("binary_sensor", "kuehlung_laeuft"))]),
        zahl(e("number", "hysterese_heizen"), "Hysterese Heizen", sichtbar=[da(e("number", "hysterese_heizen"))]),
        zahl(e("number", "hysterese_kuehlen"), "Hysterese Kühlen", sichtbar=[da(e("number", "hysterese_kuehlen"))]),
        hinweis(
            "**Heizstab und Kühllüfter sind noch nicht zugeordnet.** Die Automatik überwacht die Temperatur, "
            "regelt aber erst, wenn du unter *Einstellungen → Geräte & Dienste → peBs Aquarium-Automatik → "
            "Konfigurieren → Heizstab und Kühlung* die Steckdosen auswählst.",
            keine_regelung,
        ),
    ])
    sicherheit = abschnitt([
        kopf("Sicherheit", "mdi:shield-check"),
        kachel(e("binary_sensor", "sensorstoerung"), "Sensorstörung", 6),
        kachel(e("binary_sensor", "temperaturalarm"), "Temperaturalarm", 6),
        kachel(e("binary_sensor", "sensoren_uneinig"), "Sensoren uneinig", 6,
               sichtbar=[da(e("binary_sensor", "sensoren_uneinig"))]),
        kachel(e("binary_sensor", "heizung_unwirksam"), "Heizung unwirksam", 6,
               sichtbar=[da(e("binary_sensor", "heizung_unwirksam"))]),
        {
            "type": "markdown",
            "grid_options": {"columns": "full"},
            "content": (
                "{% set s = 'sensor.aquarium_status' %}"
                "{% set g = {'sensorausfall': 'Sensor ausgefallen', 'wartung': 'Wartung', 'leckage': 'Leckage', "
                "'messwert_fehlt': 'kein Messwert', 'unter_min': 'unter Mindesttemperatur', "
                "'ueber_max': 'über Höchsttemperatur', 'ziel_erreicht': 'Ziel erreicht', "
                "'wechselsperre': 'Wechselsperre', 'hoechsttemperatur': 'Höchsttemperatur erreicht', "
                "'mindesttemperatur': 'Mindesttemperatur erreicht', 'manuell_ein': 'von Hand ein', "
                "'manuell_aus': 'von Hand aus', 'im_bereich': 'im Sollbereich', "
                "'nicht_eingerichtet': 'nicht eingerichtet'} %}"
                "{% set v = {'nicht_verfuegbar': 'nicht verfügbar', 'ausserhalb': 'außerhalb des Bereichs', "
                "'raum': 'zu weit von der Raumtemperatur', 'sprung': 'unplausibler Sprung', 'veraltet': 'veraltet'} %}"
                "**Regelung:** {{ g.get(state_attr(s, 'grund'), state_attr(s, 'grund')) }}  \n"
                "Heizen bis **{{ state_attr(s, 'heizen_bis') }} °C** · Kühlen ab **{{ state_attr(s, 'kuehlen_bis') }} °C**"
                "{% set w = state_attr(s, 'zuletzt_verworfen') %}"
                "{% if w %}  \nZuletzt verworfen: {{ w.wert }} °C – {{ v.get(w.grund, w.grund) }} "
                "({{ as_timestamp(w.zeit) | timestamp_custom('%d.%m. %H:%M') }}){% endif %}"
            ),
        },
    ])
    return ansicht("Temperatur", "temperatur", "mdi:thermometer-water", [verlauf, regelung, sicherheit])


# ---------------------------------------------------------------------------- Strom und Kosten

def ansicht_strom() -> dict[str, Any]:
    g = lambda k: e("sensor", f"gesamt_{k}")  # noqa: E731
    gesamt = abschnitt([
        kopf("Ganzes Aquarium", "mdi:lightning-bolt"),
        kachel(S18_LEISTUNG, "Leistung jetzt", "full", features=[{"type": "trend-graph", "hours_to_show": 24}]),
        kachel(g("energie_tag"), "Heute", 6, sichtbar=[da(g("energie_tag"))]),
        kachel(g("kosten_tag"), "Kosten heute", 6, sichtbar=[da(g("kosten_tag"))]),
        kachel(g("energie_monat"), "Monat", 6, sichtbar=[da(g("energie_monat"))]),
        kachel(g("kosten_monat"), "Kosten Monat", 6, sichtbar=[da(g("kosten_monat"))]),
        kachel(g("energie_jahr"), "Jahr", 6, sichtbar=[da(g("energie_jahr"))]),
        kachel(g("kosten_jahr"), "Kosten Jahr", 6, sichtbar=[da(g("kosten_jahr"))]),
        kachel(g("energie_stunde"), "Diese Stunde", 6, sichtbar=[da(g("energie_stunde"))]),
        kachel(g("kosten_stunde"), "Kosten Stunde", 6, sichtbar=[da(g("kosten_stunde"))]),
        kachel(e("sensor", "strompreis_aktuell"), "Strompreis", 6, sichtbar=[da(e("sensor", "strompreis_aktuell"))]),
        kachel(e("number", "strompreis"), "Fester Preis (Ersatz)", 6, sichtbar=[da(e("number", "strompreis"))]),
    ])
    verlauf = abschnitt([
        kopf("Verlauf", "mdi:chart-bar"),
        {
            "type": "statistics-graph",
            "title": "Verbrauch je Tag",
            "entities": [{"entity": S18_VERBRAUCH, "name": "kWh"}],
            "stat_types": ["change"],
            "period": "day",
            "days_to_show": 30,
            "chart_type": "bar",
            "grid_options": {"columns": "full", "rows": 5},
        },
        {
            "type": "statistics-graph",
            "title": "Kosten je Tag",
            "entities": [{"entity": g("kosten"), "name": "€"}],
            "stat_types": ["change"],
            "period": "day",
            "days_to_show": 30,
            "chart_type": "bar",
            "grid_options": {"columns": "full", "rows": 5},
            "visibility": [da(g("kosten"))],
        },
        {
            "type": "statistics-graph",
            "title": "Kosten je Monat",
            "entities": [{"entity": g("kosten"), "name": "€"}],
            "stat_types": ["change"],
            "period": "month",
            "days_to_show": 365,
            "chart_type": "bar",
            "grid_options": {"columns": "full", "rows": 5},
            "visibility": [da(g("kosten"))],
        },
    ])
    je_geraet_karten: list[dict[str, Any]] = [kopf("Je Gerät", "mdi:power-socket-de")]
    for key, name in GERAETE.items():
        je_geraet_karten += [
            kachel(e("sensor", f"{key}_energie_tag"), f"{name} heute", 6, sichtbar=[da(e("sensor", f"{key}_energie_tag"))],
                   inhalt=["state"]),
            kachel(e("sensor", f"{key}_kosten_monat"), f"{name} Monat", 6, sichtbar=[da(e("sensor", f"{key}_kosten_monat"))]),
            kachel(e("sensor", f"{key}_laufzeit_tag"), f"{name} Laufzeit heute", 6,
                   sichtbar=[da(e("sensor", f"{key}_laufzeit_tag"))]),
            kachel(e("sensor", f"{key}_leistung"), f"{name} Leistung", 6, sichtbar=[da(e("sensor", f"{key}_leistung"))]),
        ]
    alle_geraete = [e("sensor", f"{k}_energie_tag") for k in GERAETE]
    je_geraet_karten.append(
        hinweis(
            "Für Werte **je Gerät** bei der Einrichtung je Steckdose einen Stromzähler oder die Nennleistung "
            "(Watt) eintragen – dann rechnet die Automatik Leistung × Einschaltdauer.",
            [fehlt(x) for x in alle_geraete],
        )
    )
    je_geraet = abschnitt(je_geraet_karten)
    herkunft = abschnitt([
        kopf("Stromherkunft", "mdi:solar-power-variant"),
        kachel("sensor.aquarium_anteil_pv", "PV", 4, icon="mdi:solar-power"),
        kachel("sensor.aquarium_anteil_akku", "Akku", 4, icon="mdi:home-battery"),
        kachel("sensor.aquarium_anteil_netz", "Netz", 4, icon="mdi:transmission-tower"),
        kachel("sensor.aquarium_strom_aus_pv", "aus PV", 4, icon="mdi:solar-power"),
        kachel("sensor.aquarium_strom_aus_akku", "aus Akku", 4, icon="mdi:home-battery"),
        kachel("sensor.aquarium_strom_aus_netz", "aus Netz", 4, icon="mdi:transmission-tower"),
    ])
    return ansicht("Strom & Kosten", "strom", "mdi:lightning-bolt", [gesamt, verlauf, je_geraet, herkunft])


# ---------------------------------------------------------------------------- Filter und Pumpe

def ansicht_filter() -> dict[str, Any]:
    stoerungen = {
        "communication_error": "Kommunikation",
        "motor_overcurrent": "Überstrom",
        "motor_overvoltage": "Überspannung",
        "motor_undervoltage": "Unterspannung",
        "motor_stall": "Motor blockiert",
        "no_load": "Leerlauf",
        "over_temperature": "Übertemperatur",
    }
    pumpe = abschnitt([
        kopf("Filterpumpe", "mdi:pump", [alarm_badge(e("binary_sensor", "filterpumpe_stoerung"), "Störung")]),
        kachel(PUMPE, "Pumpe", 6),
        kachel(e("binary_sensor", "filterpumpe_stoerung"), "Störung", 6),
        kachel(f"number.{JEBAO}_motor_speed", "Drehzahl", "full", features=[{"type": "numeric-input", "style": "buttons"}]),
        kachel(FUTTER, "Futterpause", 6, icon="mdi:food-drumstick"),
        zahl(e("number", "futterpause_dauer"), "Dauer", 6),
        {
            "type": "history-graph",
            "title": "Pumpe (48 h)",
            "hours_to_show": 48,
            "entities": [{"entity": PUMPE, "name": "Pumpe"}, {"entity": f"number.{JEBAO}_motor_speed", "name": "Drehzahl"}],
            "grid_options": {"columns": "full", "rows": 4},
        },
    ])
    melder = abschnitt(
        [kopf("Störmelder der Pumpe", "mdi:alert-circle-outline", stil="subtitle")]
        + [kachel(f"binary_sensor.{JEBAO}_{k}", n, 6) for k, n in stoerungen.items()]
    )
    filter_ = abschnitt([
        kopf("Filterreinigung", "mdi:air-filter", [alarm_badge(e("binary_sensor", "filterreinigung_faellig"), "fällig", "amber")]),
        kachel(FILTER, "Nächste Reinigung", "full", icon="mdi:air-filter"),
        kachel(e("sensor", "filterreinigung_naechste"), "Datum", 6),
        kachel(e("sensor", "filterreinigung_in_tagen"), "In Tagen", 6),
        kachel(e("date", "filter_zuletzt_gereinigt"), "Zuletzt gereinigt", "full", features=[{"type": "date-set"}]),
        zahl(e("number", "filter_intervall"), "Reinigungszyklus"),
        taste(e("button", "filter_gereinigt"), "Filter heute gereinigt", "Filter als heute gereinigt eintragen?",
              "full", icon="mdi:check-circle-outline"),
    ])
    return ansicht("Filter & Pumpe", "filter", "mdi:pump", [pumpe, filter_, melder])


# ---------------------------------------------------------------------------- Licht und CO2

def ansicht_licht_co2() -> dict[str, Any]:
    def zeit(key: str, name: str) -> dict[str, Any]:
        eid = e("time", key)
        return kachel(eid, name, 6, icon="mdi:clock-outline", sichtbar=[da(eid)])

    co2 = abschnitt([
        kopf("CO2", "mdi:molecule-co2", [alarm_badge(e("binary_sensor", "ph_alarm"), "pH")]),
        kachel(CO2, "CO2", 6),
        kachel(e("switch", "co2_automatik"), "Automatik", 6, icon="mdi:robot"),
        kachel(e("sensor", "co2_plan"), "Plan heute", "full", icon="mdi:calendar-clock"),
        zeit("co2_an_werktag", "An (Werktag)"),
        zeit("co2_aus_werktag", "Aus (Werktag)"),
        zeit("co2_an_wochenende", "An (Wochenende)"),
        zeit("co2_aus_wochenende", "Aus (Wochenende)"),
        zeit("co2_pause_von", "Pause ab"),
        zeit("co2_pause_bis", "Pause bis"),
        zahl(e("number", "co2_vorlauf"), "Vorlauf vor Licht", sichtbar=[da(e("number", "co2_vorlauf"))]),
        zahl(e("number", "co2_frueher_aus"), "Früher aus", sichtbar=[da(e("number", "co2_frueher_aus"))]),
        zahl(e("number", "ph_ziel"), "pH-Ziel", sichtbar=[da(e("number", "ph_ziel"))]),
        zahl(e("number", "ph_hysterese"), "pH-Hysterese", sichtbar=[da(e("number", "ph_hysterese"))]),
        zahl(e("number", "ph_alarm_unter"), "pH-Alarm unter", sichtbar=[da(e("number", "ph_alarm_unter"))]),
        {
            "type": "history-graph",
            "title": "CO2 (48 h)",
            "hours_to_show": 48,
            "entities": [{"entity": CO2, "name": "CO2"}],
            "grid_options": {"columns": "full", "rows": 3},
        },
        hinweis(
            "**Umstellen:** Zuerst deine bisherige Automation *Aqua CO2 Zeitschaltung* ausschalten, dann hier "
            "*Automatik* einschalten – sonst schalten beide.",
            [{"condition": "state", "entity": e("switch", "co2_automatik"), "state": "off"},
             {"condition": "state", "entity": "automation.aquarium_co2_zeitplan", "state": "on"}],
        ),
    ])
    licht_da = e("switch", "lichtautomatik")
    licht = abschnitt([
        kopf("Beleuchtung", "mdi:lightbulb-on-outline"),
        kachel(e("switch", "beleuchtung"), "Licht", 6),
        kachel(licht_da, "Automatik", 6, icon="mdi:robot"),
        kachel(e("sensor", "licht_plan"), "Plan heute", "full", icon="mdi:calendar-clock", sichtbar=[da(e("sensor", "licht_plan"))]),
        kachel(e("sensor", "licht_helligkeit_soll"), "Helligkeit soll", 6, sichtbar=[da(e("sensor", "licht_helligkeit_soll"))]),
        zahl(e("number", "licht_helligkeit"), "Helligkeit", 12, "slider", sichtbar=[da(e("number", "licht_helligkeit"))]),
        zahl(e("number", "licht_sonnenaufgang"), "Sonnenaufgang", sichtbar=[da(e("number", "licht_sonnenaufgang"))]),
        zahl(e("number", "licht_sonnenuntergang"), "Sonnenuntergang", sichtbar=[da(e("number", "licht_sonnenuntergang"))]),
        zeit("licht_an_werktag", "An (Werktag)"),
        zeit("licht_aus_werktag", "Aus (Werktag)"),
        zeit("licht_an_wochenende", "An (Wochenende)"),
        zeit("licht_aus_wochenende", "Aus (Wochenende)"),
        zeit("licht_pause_von", "Pause ab"),
        zeit("licht_pause_bis", "Pause bis"),
    ], sichtbar=[da(licht_da)])
    licht_hinweis = abschnitt([
        kopf("Beleuchtung", "mdi:lightbulb-on-outline"),
        hinweis(
            "Die Lichtplanung ist noch nicht eingerichtet – der Sunriser schaltet mit seiner eigenen Zeitschaltung. "
            "Wenn du willst, richtest du sie unter *Konfigurieren → Beleuchtung* ein (Werktag/Wochenende, "
            "Helligkeit, Sonnenauf- und -untergang).",
            [fehlt(licht_da)],
        ),
    ], sichtbar=[fehlt(licht_da)])
    return ansicht("Licht & CO2", "licht-co2", "mdi:molecule-co2", [co2, licht, licht_hinweis])


# ---------------------------------------------------------------------------- Wasser und Dünger

def ansicht_wasser() -> dict[str, Any]:
    nf_da = e("switch", "nachfuellautomatik")
    leck_da = e("binary_sensor", "leckage")
    nachfuellen = abschnitt([
        kopf("Nachfüllautomatik", "mdi:water-plus", [
            alarm_badge(e("binary_sensor", "nachfuellen_gesperrt"), "gesperrt"),
            alarm_badge(e("binary_sensor", "wasserstand_niedrig"), "niedrig", "amber"),
        ]),
        kachel(e("sensor", "nachfuellen_status"), "Status", "full"),
        kachel(nf_da, "Automatik", 6, icon="mdi:robot"),
        kachel(e("binary_sensor", "nachfuellen_laeuft"), "Pumpe läuft", 6),
        kachel(e("binary_sensor", "wasserstand_niedrig"), "Wasserstand niedrig", 6),
        kachel(e("binary_sensor", "nachfuellen_gesperrt"), "Gesperrt", 6),
        kachel(e("sensor", "nachfuellen_heute"), "Heute", 6),
        kachel(e("sensor", "nachfuellen_laeufe_heute"), "Läufe heute", 6),
        kachel(e("sensor", "nachfuellen_letzte"), "Zuletzt", 6),
        kachel(e("sensor", "nachfuellen_gesamt"), "Gesamt", 6),
        kachel(e("sensor", "nachfuellen_vorrat"), "Vorrat", 6, sichtbar=[da(e("sensor", "nachfuellen_vorrat"))]),
        taste(e("button", "nachfuellen_jetzt"), "Jetzt nachfüllen", "Jetzt einmal nachfüllen?", icon="mdi:water-pump"),
        taste(e("button", "nachfuellen_entsperren"), "Entsperren", "Nachfüllautomatik entsperren? Vorher die Ursache prüfen!",
              icon="mdi:lock-open-variant"),
        taste(e("button", "nachfuellen_vorrat_aufgefuellt"), "Vorrat aufgefüllt", "Vorratsbehälter als voll eintragen?",
              icon="mdi:cup-water", sichtbar=[da(e("button", "nachfuellen_vorrat_aufgefuellt"))]),
    ], sichtbar=[da(nf_da)])
    leckage = abschnitt([
        kopf("Leckage", "mdi:water-alert", [alarm_badge(leck_da, "Leck!")]),
        kachel(leck_da, "Leckagemelder", "full"),
        taste(e("button", "leckage_quittieren"), "Leckage quittieren", "Leck beseitigt? Alarm quittieren und Geräte freigeben?",
              "full", icon="mdi:check-decagram"),
    ], sichtbar=[da(leck_da)])

    duenger_karten: list[dict[str, Any]] = [kopf("Dünger", "mdi:bottle-tonic-plus")]
    kennungen = []
    for n in (1, 2, 3, 4):
        k = lambda f, d="sensor", n=n: e(d, f"duenger_{n}_{f}")  # noqa: E731
        kennungen += [k("fuellstand"), k("rest"), k("heute")]
        duenger_karten += [
            {**kopf(f"Kanal {n}", "mdi:numeric-%d-circle-outline" % n, [alarm_badge(k("nachfuellen", "binary_sensor"), "nachfüllen", "amber")],
                    "subtitle"), "visibility": [irgendeins(k("fuellstand"), k("rest"), k("heute"))]},
            kachel(k("fuellstand"), "Füllstand", "full", features=[{"type": "bar-gauge", "min": 0, "max": 100}],
                   sichtbar=[da(k("fuellstand"))]),
            kachel(k("rest"), "Rest", 6, sichtbar=[da(k("rest"))]),
            kachel(k("reicht_noch"), "Reicht noch", 6, sichtbar=[da(k("reicht_noch"))]),
            kachel(k("heute"), "Heute dosiert", 6, sichtbar=[da(k("heute"))]),
            kachel(k("letzte_dosierung"), "Zuletzt", 6, sichtbar=[da(k("letzte_dosierung"))]),
            taste(k("aufgefuellt", "button"), "Aufgefüllt", "Behälter als voll eintragen?", "full", icon="mdi:refresh",
                  sichtbar=[da(k("aufgefuellt", "button"))]),
            {
                "type": "statistics-graph",
                "title": "Dosiert je Tag",
                "entities": [{"entity": k("gesamt"), "name": "ml"}],
                "stat_types": ["change"],
                "period": "day",
                "days_to_show": 14,
                "chart_type": "bar",
                "grid_options": {"columns": "full", "rows": 4},
                "visibility": [da(k("gesamt"))],
            },
        ]
    duenger = abschnitt(duenger_karten, sichtbar=[irgendeins(*kennungen)])

    nichts = [fehlt(nf_da), fehlt(leck_da)] + [fehlt(x) for x in kennungen]
    leer = abschnitt([
        kopf("Wasser & Dünger", "mdi:water-plus"),
        hinweis(
            "Hier erscheinen **Nachfüllautomatik**, **Leckagemelder** und **Dünger**, sobald du sie unter "
            "*Einstellungen → Geräte & Dienste → peBs Aquarium-Automatik → Konfigurieren* einrichtest.",
            nichts,
        ),
    ], sichtbar=nichts)
    return ansicht("Wasser & Dünger", "wasser", "mdi:water-plus", [nachfuellen, leckage, duenger, leer])


# ---------------------------------------------------------------------------- System

def ansicht_system() -> dict[str, Any]:
    nicht = e("binary_sensor", "nicht_erreichbar")
    erreichbarkeit = abschnitt([
        kopf("Erreichbarkeit", "mdi:lan-check", [alarm_badge(nicht, "offline", "orange")]),
        kachel(nicht, "Geräte nicht erreichbar", "full"),
        kachel(e("sensor", "ausfaelle_heute"), "Ausfälle heute", 6, icon="mdi:counter"),
        kachel(e("sensor", "ausfaelle_gesamt"), "Ausfälle gesamt", 6, icon="mdi:counter"),
        kachel(e("sensor", "ausfalldauer_heute"), "Dauer heute", 6),
        kachel(e("sensor", "ausfalldauer_gesamt"), "Dauer gesamt", 6),
        {
            "type": "markdown",
            "grid_options": {"columns": "full"},
            "content": (
                "{% set s = 'sensor.aquarium_letzter_ausfall' %}"
                "{% if states(s) not in ['unknown', 'unavailable'] %}"
                "**Letzter Ausfall:** {{ state_attr(s, 'name') }} am "
                "{{ as_timestamp(states(s)) | timestamp_custom('%d.%m. um %H:%M') }}, "
                "Dauer {{ state_attr(s, 'dauer') }}{{ ' (läuft noch)' if state_attr(s, 'laeuft_noch') }}  \n"
                "_{{ state_attr(s, 'diagnose') or '' }}_"
                "{% else %}Bisher kein Ausfall erfasst.{% endif %}\n\n"
                "| Gerät | | heute | gesamt | zuletzt |\n|:--|:-:|--:|--:|:--|\n"
                "{% for d in (state_attr('sensor.aquarium_ausfaelle_heute', 'geraete') or []) | sort(attribute='name') %}"
                "| {{ d.name }} | {{ '✅' if d.erreichbar else '❌' }} | {{ d.heute }} | {{ d.gesamt }} | "
                "{{ d.letzte_dauer if d.letzter_beginn else '–' }} |\n{% endfor %}"
            ),
        },
    ], spalten=2)
    wartung = abschnitt([
        kopf("Wartung", "mdi:wrench"),
        kachel(WARTUNG, "Wartung (Wasserwechsel)", "full", icon="mdi:wrench"),
        zahl(e("number", "wartung_dauer"), "Dauer"),
        {
            "type": "logbook",
            "title": "Protokoll",
            "hours_to_show": 72,
            "target": {"entity_id": [STATUS, e("sensor", "letzter_ausfall"), WARTUNG, FUTTER, PUMPE, CO2]},
            "grid_options": {"columns": "full", "rows": 8},
        },
    ])
    return ansicht("System", "system", "mdi:lan-check", [erreichbarkeit, wartung])


def main() -> None:
    ansichten = [
        ansicht_temperatur(), ansicht_strom(), ansicht_filter(), ansicht_licht_co2(), ansicht_wasser(), ansicht_system(),
    ]
    patch = [
        {"op": "add", "path": "/views/0/title", "value": "Übersicht"},
        {"op": "add", "path": "/views/0/sections/0", "value": uebersicht_abschnitt()},
    ] + [{"op": "add", "path": "/views/-", "value": a} for a in ansichten]
    ordner = Path(__file__).parent
    (ordner / "dashboard_patch.json").write_text(json.dumps(patch, ensure_ascii=False, separators=(",", ":")))
    (ordner / "dashboard_ansichten.json").write_text(
        json.dumps({"uebersicht_abschnitt": uebersicht_abschnitt(), "ansichten": ansichten}, ensure_ascii=False, indent=1)
    )
    print(f"{len(patch)} Patch-Schritte, {len(json.dumps(patch, ensure_ascii=False, separators=(',', ':')))} Zeichen")


if __name__ == "__main__":
    main()
