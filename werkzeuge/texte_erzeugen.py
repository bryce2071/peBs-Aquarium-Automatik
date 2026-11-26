"""Erzeugt translations/de.json, translations/en.json und icons.json.

Alle Texte der Oberfläche stehen hier an einer Stelle. Nach Änderungen:

    python werkzeuge/texte_erzeugen.py

Die Tests prüfen, dass die erzeugten Dateien aktuell sind und zum Code passen.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ORDNER = Path(__file__).resolve().parents[1] / "custom_components" / "pebs_aquarium"

GERAETE = {
    "heizstab": ("Heizstab", "Heater", "mdi:heating-coil"),
    "kuehlung": ("Kühlung", "Cooling", "mdi:fan"),
    "beleuchtung": ("Beleuchtung", "Lighting", "mdi:lightbulb-outline"),
    "filterpumpe": ("Filterpumpe", "Filter pump", "mdi:pump"),
    "co2": ("CO2", "CO2", "mdi:molecule-co2"),
    "gesamt": ("Gesamt", "Total", "mdi:sigma"),
}
PERIODEN = {
    "stunde": ("diese Stunde", "this hour"),
    "tag": ("heute", "today"),
    "monat": ("dieser Monat", "this month"),
    "jahr": ("dieses Jahr", "this year"),
}

GRUENDE = {
    "sensorausfall": ("Sensorausfall", "Sensor failure"),
    "wartung": ("Wartung", "Maintenance"),
    "leckage": ("Leckage", "Leak"),
    "messwert_fehlt": ("Messwert fehlt", "Reading missing"),
    "unter_min": ("Unter Mindesttemperatur", "Below minimum"),
    "ueber_max": ("Über Höchsttemperatur", "Above maximum"),
    "ziel_erreicht": ("Ziel erreicht", "Target reached"),
    "wechselsperre": ("Wechselsperre", "Changeover lock"),
    "hoechsttemperatur": ("Höchsttemperatur erreicht", "Maximum reached"),
    "mindesttemperatur": ("Mindesttemperatur erreicht", "Minimum reached"),
    "manuell_ein": ("Von Hand ein", "Manually on"),
    "manuell_aus": ("Von Hand aus", "Manually off"),
    "im_bereich": ("Im Zielbereich", "In range"),
    "nicht_eingerichtet": ("Nicht eingerichtet", "Not set up"),
}
STATUS = {
    "sensorstoerung": ("Sensorstörung", "Sensor failure", "mdi:thermometer-alert"),
    "wartung": ("Wartung", "Maintenance", "mdi:wrench-clock"),
    "leckage": ("Leckage", "Leak", "mdi:water-alert"),
    "pruefung": ("Messwert wird geprüft", "Checking reading", "mdi:timer-sand"),
    "heizt": ("Heizt", "Heating", "mdi:heating-coil"),
    "kuehlt": ("Kühlt", "Cooling", "mdi:fan"),
    "wartet": ("Wartet (Wechselsperre)", "Waiting (changeover lock)", "mdi:timer-lock-outline"),
    "zu_kalt": ("Zu kalt", "Too cold", "mdi:thermometer-low"),
    "zu_warm": ("Zu warm", "Too warm", "mdi:thermometer-high"),
    "ok": ("Im Zielbereich", "In range", "mdi:check-circle-outline"),
}
NF_STATUS = {
    "aus": ("Aus", "Off", "mdi:water-off-outline"),
    "bereit": ("Bereit", "Ready", "mdi:water-check-outline"),
    "wartet": ("Wartet", "Waiting", "mdi:timer-sand"),
    "pause": ("Pause (Wartung)", "Paused (maintenance)", "mdi:pause-circle-outline"),
    "laeuft": ("Füllt nach", "Topping off", "mdi:water-pump"),
    "nachlauf": ("Nachlauf", "Overrun", "mdi:water-pump"),
    "gesperrt": ("Gesperrt", "Locked", "mdi:water-alert"),
}
MODUS = {
    "automatik": ("Automatik", "Automatic", "mdi:robot-outline"),
    "ein": ("Ein", "On", "mdi:power-plug"),
    "aus": ("Aus", "Off", "mdi:power-plug-off"),
}

# key: (deutsch, englisch, Symbol, Zustände | None)
SENSOREN: dict[str, tuple[str, str, str, dict[str, tuple[str, str, str]] | None]] = {
    "wassertemperatur": ("Wassertemperatur", "Water temperature", "mdi:thermometer-water", None),
    "status": ("Status", "Status", "mdi:fishbowl-outline", STATUS),
    "aufheizprognose": ("Zieltemperatur erreicht ca.", "Target temperature reached approx.", "mdi:timer-outline", None),
    "aufheizrate": ("Aufheizrate", "Heating rate", "mdi:chart-line-variant", None),
    "abkuehlrate": ("Abkühlrate", "Cooling-down rate", "mdi:thermometer-minus", None),
    "minimum_erreicht": ("Mindesttemperatur erreicht ca.", "Minimum temperature reached approx.", "mdi:thermometer-chevron-down", None),
    "kuehlrate": ("Kühlrate", "Cooling rate", "mdi:snowflake-thermometer", None),
    "strompreis_aktuell": ("Strompreis aktuell", "Current electricity price", "mdi:currency-eur", None),
    "filterreinigung": ("Filterreinigung", "Filter cleaning", "mdi:air-filter", None),
    "filterreinigung_naechste": ("Nächste Filterreinigung", "Next filter cleaning", "mdi:calendar-clock", None),
    "filterreinigung_in_tagen": ("Filterreinigung in Tagen", "Filter cleaning in days", "mdi:calendar-range", None),
    "wasserwechsel_letzter": ("Letzter Wasserwechsel", "Last water change", "mdi:water-sync", None),
    "wasserwechsel_tage_seit": ("Tage seit Wasserwechsel", "Days since water change", "mdi:calendar-range", None),
    "wasserwechsel_30_tage": ("Wasserwechsel letzte 30 Tage", "Water change last 30 days", "mdi:water-percent", None),
    "wasserwechsel_naechster": ("Nächster Wasserwechsel", "Next water change", "mdi:calendar-clock", None),
    "licht_plan": ("Lichtplan heute", "Light schedule today", "mdi:calendar-clock", None),
    "licht_dauer": ("Lichtdauer heute", "Light duration today", "mdi:sun-clock-outline", None),
    "licht_an_heute": ("Licht an heute", "Light on today", "mdi:lightbulb-on-outline", None),
    "licht_helligkeit_soll": ("Helligkeit Soll", "Target brightness", "mdi:brightness-6", None),
    "co2_plan": ("CO2-Plan heute", "CO2 schedule today", "mdi:calendar-clock", None),
    "nachfuellen_status": ("Nachfüllautomatik Status", "Top-off status", "mdi:water-pump", NF_STATUS),
    "nachfuellen_heute": ("Nachgefüllt heute", "Topped off today", "mdi:water-plus", None),
    "nachfuellen_gesamt": ("Nachgefüllt gesamt", "Topped off total", "mdi:water-plus-outline", None),
    "nachfuellen_laeufe_heute": ("Nachfüllungen heute", "Top-offs today", "mdi:counter", None),
    "nachfuellen_letzte": ("Letzte Nachfüllung", "Last top-off", "mdi:history", None),
    "nachfuellen_vorrat": ("Nachfüllvorrat", "Top-off reservoir", "mdi:cup-water", None),
    "duenger_rest": ("{name} Restmenge", "{name} remaining", "mdi:bottle-tonic-outline", None),
    "duenger_fuellstand": ("{name} Füllstand", "{name} level", "mdi:gauge", None),
    "duenger_heute": ("{name} heute dosiert", "{name} dosed today", "mdi:eyedropper", None),
    "duenger_gesamt": ("{name} dosiert gesamt", "{name} dosed total", "mdi:eyedropper-plus", None),
    "duenger_letzte_dosierung": ("{name} letzte Dosierung", "{name} last dose", "mdi:history", None),
    "duenger_reicht_noch": ("{name} reicht noch", "{name} lasts", "mdi:calendar-end", None),
    "ausfaelle_heute": ("Ausfälle heute", "Outages today", "mdi:lan-disconnect", None),
    "ausfaelle_gesamt": ("Ausfälle gesamt", "Outages total", "mdi:counter", None),
    "ausfalldauer_heute": ("Ausfalldauer heute", "Outage time today", "mdi:timer-alert-outline", None),
    "ausfalldauer_gesamt": ("Ausfalldauer gesamt", "Outage time total", "mdi:timer-alert", None),
    "letzter_ausfall": ("Letzter Ausfall", "Last outage", "mdi:history", None),
}
for _g, (_de, _en, _sym) in GERAETE.items():
    SENSOREN[f"{_g}_leistung"] = (f"{_de} Leistung", f"{_en} power", "mdi:flash", None)
    SENSOREN[f"{_g}_energie"] = (f"{_de} Energie Zählerstand", f"{_en} energy meter", "mdi:lightning-bolt", None)
    SENSOREN[f"{_g}_kosten"] = (f"{_de} Kosten Zählerstand", f"{_en} cost meter", "mdi:cash", None)
    for _p, (_pde, _pen) in PERIODEN.items():
        SENSOREN[f"{_g}_energie_{_p}"] = (f"{_de} Energie {_pde}", f"{_en} energy {_pen}", "mdi:lightning-bolt-outline", None)
        SENSOREN[f"{_g}_kosten_{_p}"] = (f"{_de} Kosten {_pde}", f"{_en} cost {_pen}", "mdi:cash-multiple", None)
    if _g != "gesamt":
        SENSOREN[f"{_g}_laufzeit_tag"] = (f"{_de} Laufzeit heute", f"{_en} runtime today", "mdi:timer-outline", None)

BINAER = {
    "heizstab_laeuft": ("Heizstab läuft", "Heater running", "mdi:heating-coil", "mdi:radiator-off"),
    "kuehlung_laeuft": ("Kühlung läuft", "Cooling running", "mdi:fan", "mdi:fan-off"),
    "sensorstoerung": ("Temperatursensor gestört", "Temperature sensor failure", "mdi:thermometer-alert", "mdi:thermometer-check"),
    "sensoren_uneinig": ("Temperatursensoren uneinig", "Temperature sensors disagree", "mdi:thermometer-lines", "mdi:thermometer-check"),
    "temperaturalarm": ("Temperaturalarm", "Temperature alarm", "mdi:thermometer-alert", "mdi:thermometer-check"),
    "heizung_unwirksam": ("Heizung unwirksam", "Heater ineffective", "mdi:radiator-disabled", "mdi:radiator"),
    "filterpumpe_stoerung": ("Filterpumpe Störung", "Filter pump fault", "mdi:pump-off", "mdi:pump"),
    "filterreinigung_faellig": ("Filterreinigung fällig", "Filter cleaning due", "mdi:air-filter", "mdi:check-circle-outline"),
    "ph_alarm": ("pH-Alarm", "pH alarm", "mdi:ph", "mdi:ph"),
    "nachfuellen_laeuft": ("Nachfüllen läuft", "Top-off running", "mdi:water-pump", "mdi:water-pump-off"),
    "nachfuellen_gesperrt": ("Nachfüllautomatik gesperrt", "Top-off locked", "mdi:water-alert", "mdi:water-check"),
    "wasserstand_niedrig": ("Wasserstand niedrig", "Water level low", "mdi:waves-arrow-down", "mdi:waves"),
    "leckage": ("Leckage", "Leak", "mdi:water-alert", "mdi:water-check"),
    "nicht_erreichbar": ("Geräte nicht erreichbar", "Devices unreachable", "mdi:lan-disconnect", "mdi:lan-connect"),
    "duenger_nachfuellen": ("{name} nachfüllen", "{name} refill", "mdi:bottle-tonic-plus", "mdi:bottle-tonic"),
}

AUSWAHL = {
    "heizstab_modus": ("Heizstab Modus", "Heater mode"),
    "kuehlung_modus": ("Kühlung Modus", "Cooling mode"),
}
#: Auswahlen ohne feste Zustände (Optionen kommen aus den Daten)
AUSWAHL_FREI = {
    "wasserwechsel_eintrag": ("Wasserwechsel bearbeiten", "Edit water change", "mdi:format-list-bulleted"),
}

ZAHLEN = {
    "mindesttemperatur": ("Mindesttemperatur", "Minimum temperature", "mdi:thermometer-chevron-down"),
    "hoechsttemperatur": ("Höchsttemperatur", "Maximum temperature", "mdi:thermometer-chevron-up"),
    "hysterese_heizen": ("Hysterese Heizen", "Heating hysteresis", "mdi:arrow-expand-vertical"),
    "hysterese_kuehlen": ("Hysterese Kühlen", "Cooling hysteresis", "mdi:arrow-expand-vertical"),
    "strompreis": ("Strompreis (fest)", "Electricity price (fixed)", "mdi:currency-eur"),
    "wartung_dauer": ("Wartung Dauer", "Maintenance duration", "mdi:timer-cog-outline"),
    "futterpause_dauer": ("Fütterungspause Dauer", "Feeding pause duration", "mdi:timer-cog-outline"),
    "filter_intervall": ("Filter Reinigungsintervall", "Filter cleaning interval", "mdi:calendar-sync"),
    "filter_intervall_monate": ("Filter Reinigungsintervall (Monate)", "Filter cleaning interval (months)", "mdi:calendar-sync"),
    "wasserwechsel_prozent": ("Wasserwechsel Menge", "Water change amount", "mdi:water-percent"),
    "wasserwechsel_intervall": ("Wasserwechsel Erinnerung alle", "Water change reminder every", "mdi:calendar-sync"),
    "licht_helligkeit": ("Helligkeit", "Brightness", "mdi:brightness-6"),
    "licht_sonnenaufgang": ("Sonnenaufgang Dauer", "Sunrise duration", "mdi:weather-sunset-up"),
    "licht_sonnenuntergang": ("Sonnenuntergang Dauer", "Sunset duration", "mdi:weather-sunset-down"),
    "licht_dimmzeit": ("Dimmzeit bei Pausen", "Dimming time for breaks", "mdi:transition"),
    "licht_hand_helligkeit": ("Helligkeit von Hand", "Manual brightness", "mdi:brightness-percent"),
    "licht_hand_dauer": ("Von Hand: zurück zum Plan nach", "Manual: back to schedule after", "mdi:timer-sand"),
    "co2_vorlauf": ("CO2 vor Licht an", "CO2 before light on", "mdi:clock-start"),
    "co2_frueher_aus": ("CO2 aus vor Licht aus", "CO2 off before light off", "mdi:clock-end"),
    "ph_ziel": ("pH Ziel", "pH target", "mdi:ph"),
    "ph_hysterese": ("pH Hysterese", "pH hysteresis", "mdi:arrow-expand-vertical"),
    "ph_alarm_unter": ("pH Alarm unter", "pH alarm below", "mdi:alert-outline"),
}

SCHALTER = {
    "wartung": ("Wartung (Wasserwechsel)", "Maintenance (water change)", "mdi:wrench-clock", "mdi:wrench-outline"),
    "futterpause": ("Fütterungspause", "Feeding pause", "mdi:fish", "mdi:fish-off"),
    "filterpumpe": ("Filterpumpe", "Filter pump", "mdi:pump", "mdi:pump-off"),
    "beleuchtung": ("Beleuchtung", "Lighting", "mdi:lightbulb-on-outline", "mdi:lightbulb-off-outline"),
    "co2": ("CO2", "CO2", "mdi:molecule-co2", "mdi:molecule-co2"),
    "lichtautomatik": ("Lichtautomatik", "Light automation", "mdi:lightbulb-auto", "mdi:lightbulb-auto-outline"),
    "co2_automatik": ("CO2-Automatik", "CO2 automation", "mdi:robot-outline", "mdi:robot-off-outline"),
    "nachfuellautomatik": ("Nachfüllautomatik", "Auto top-off", "mdi:water-sync", "mdi:water-off-outline"),
}

TASTEN = {
    "filter_gereinigt": ("Filter gereinigt", "Filter cleaned", "mdi:check-circle-outline"),
    "wasserwechsel_speichern": ("Wasserwechsel speichern", "Save water change", "mdi:content-save-outline"),
    "wasserwechsel_loeschen": ("Wasserwechsel löschen", "Delete water change", "mdi:delete-outline"),
    "nachfuellen_jetzt": ("Jetzt nachfüllen", "Top off now", "mdi:water-plus"),
    "nachfuellen_entsperren": ("Nachfüllautomatik entsperren", "Unlock top-off", "mdi:lock-open-variant-outline"),
    "nachfuellen_vorrat_aufgefuellt": ("Nachfüllvorrat aufgefüllt", "Reservoir refilled", "mdi:cup-water"),
    "leckage_quittieren": ("Leckalarm quittieren", "Acknowledge leak alarm", "mdi:check-decagram-outline"),
    "duenger_aufgefuellt": ("{name} aufgefüllt", "{name} refilled", "mdi:bottle-tonic-plus-outline"),
}

DATEN = {
    "filter_zuletzt_gereinigt": ("Filter zuletzt gereinigt", "Filter last cleaned", "mdi:calendar-check"),
    "filtermatte_gereinigt": ("Filtermatte {nummer} zuletzt gereinigt", "Filter mat {nummer} last cleaned", "mdi:calendar-check"),
    "wasserwechsel_datum": ("Wasserwechsel Datum", "Water change date", "mdi:calendar-edit"),
}

#: Pläne als Text (Plattform „text“)
PLAENE = {
    "lichtplan_werktag": ("Lichtplan Werktag", "Light schedule workday", "mdi:calendar-clock"),
    "lichtplan_wochenende": ("Lichtplan Wochenende", "Light schedule weekend", "mdi:calendar-weekend"),
    "co2_plan_werktag": ("CO2-Plan Werktag", "CO2 schedule workday", "mdi:calendar-clock"),
    "co2_plan_wochenende": ("CO2-Plan Wochenende", "CO2 schedule weekend", "mdi:calendar-weekend"),
}

# ----------------------------------------------------------------------
# Einstellungsseiten: Feld → (de, de-Beschreibung, en, en-Beschreibung)

ZAEHLER_DE = "Optional. Energiezähler (kWh) oder Leistung (W) der Steckdose. Ohne Zähler rechnet die Integration mit Leistung × Einschaltdauer."
ZAEHLER_EN = "Optional. Energy meter (kWh) or power (W) of the plug. Without a meter the integration uses power × on-time."
WATT_DE = "Leistung laut Typenschild in Watt – für die Schätzung ohne Zähler. 0 = unbekannt."
WATT_EN = "Rated power in watts – used for estimates without a meter. 0 = unknown."


def _geraet_felder(geraet: str, de: str, en: str, steckdose_de: str, steckdose_en: str) -> dict[str, tuple[str, str, str, str]]:
    return {
        geraet: (f"Steckdose {de}", steckdose_de, f"{en} plug", steckdose_en),
        f"{geraet}_zaehler": (f"Stromzähler {de}", ZAEHLER_DE, f"{en} energy meter", ZAEHLER_EN),
        f"{geraet}_watt": (f"Leistung {de}", WATT_DE, f"{en} power", WATT_EN),
    }


FELDER: dict[str, dict[str, tuple[str, str, str, str]]] = {
    "temperatur": {
        "temperatur": ("Wassertemperatur-Sensor", "Nach diesem Sensor werden Heizstab und Kühlung geregelt.", "Water temperature sensor", "Heater and cooling are controlled by this sensor."),
        "temperatur_2": ("Zweiter Wassertemperatur-Sensor", "Optional. Gegenprobe und Ersatz, falls der erste ausfällt. Weichen beide ab, wird nur geheizt, wenn beide zu kalt melden, und nur gekühlt, wenn beide zu warm melden.", "Second water temperature sensor", "Optional. Cross-check and backup if the first one fails. If they disagree, heating only when both report too cold and cooling only when both report too warm."),
        "raumtemperatur": ("Raumtemperatur-Sensor", "Optional. Wasserwerte, die zu weit von der Raumtemperatur abweichen, gelten als unplausibel.", "Room temperature sensor", "Optional. Water readings too far from the room temperature are treated as implausible."),
        "liter": ("Wassermenge", "Netto-Liter. Mit der Leistung des Heizstabs ergibt sich, wie schnell das Wasser warm wird (Prognose, Defekterkennung). 0 = unbekannt.", "Water volume", "Net litres. Together with the heater power this tells how fast the water warms up (forecast, fault detection). 0 = unknown."),
    },
    "heizen_kuehlen": {
        **_geraet_felder("heizstab", "Heizstab", "Heater", "Schaltbare Steckdose des Heizstabs.", "Switchable plug of the heater."),
        **_geraet_felder("kuehlung", "Kühllüfter", "Cooling fan", "Schaltbare Steckdose des Kühllüfters.", "Switchable plug of the cooling fan."),
    },
    "beleuchtung": {
        **_geraet_felder("beleuchtung", "Beleuchtung", "Lighting", "Schaltbare Steckdose der Beleuchtung.", "Switchable plug of the lighting."),
        "licht_dimmbar": ("Dimmbare Lampen", "Optional. Lampen mit Helligkeit – die Lichtautomatik dimmt sie mit Sonnenauf- und -untergang. Die Steckdose bleibt dann unangetastet.", "Dimmable lamps", "Optional. Lamps with brightness – the light automation dims them with sunrise and sunset. The plug is then left alone."),
        "licht_zeitquelle": ("Lichtzeiten", "Vorschlag für den Lichtplan: feste Uhrzeiten oder echter Sonnenstand („SA–SU“). Im Plan selbst gehen beide, z. B. „SA–13:00, 15:00–SU“.", "Light times", "Default for the light schedule: fixed times or the real sun (“SA–SU”). The schedule itself accepts both, e.g. “SA–13:00, 15:00–SU”."),
        "licht_versatz_an": ("Versatz Sonnenaufgang", "Minuten nach (+) bzw. vor (−) Sonnenaufgang – gilt für „SA“ im Plan.", "Sunrise offset", "Minutes after (+) or before (−) sunrise – applies to “SA” in the schedule."),
        "licht_versatz_aus": ("Versatz Sonnenuntergang", "Minuten nach (+) bzw. vor (−) Sonnenuntergang – gilt für „SU“ im Plan.", "Sunset offset", "Minutes after (+) or before (−) sunset – applies to “SU” in the schedule."),
        "werktag_sensor": ("Werktag-Sensor", "Optional, z. B. aus der Integration „Arbeitstag“ (mit Feiertagen). Ohne Sensor gilt Mo–Fr als Werktag.", "Workday sensor", "Optional, e.g. from the Workday integration (with holidays). Without a sensor Mon–Fri are workdays."),
    },
    "co2": {
        **_geraet_felder("co2", "CO2", "CO2", "Schaltbare Steckdose des CO2-Magnetventils.", "Switchable plug of the CO2 solenoid valve."),
        "co2_modus": ("Zeitplan", "An die Lichtzeiten gekoppelt (vor jedem Licht an ein, vor jedem Licht aus aus) oder ein eigener Plan mit beliebig vielen Zeiten.", "Schedule", "Coupled to the light times (on before each light on, off before each light off) or an own schedule with as many times as you like."),
        "ph_sensor": ("pH-Sensor", "Optional. CO2 läuft dann nur, solange der pH über dem Zielwert liegt; unter der Alarmgrenze wird CO2 abgeschaltet und gemeldet.", "pH sensor", "Optional. CO2 then only runs while the pH is above the target; below the alarm limit CO2 is switched off and reported."),
    },
    "filterpumpe": {
        "filterart": ("Filterung mit", "Bestimmt, was sinnvoll ist: Beim Filterbecken gibt es keine Fütterungspause, bei Filterbecken und Hamburger Mattenfilter wird der Reinigungszyklus in Monaten eingestellt.", "Filtration", "Decides what makes sense: a sump has no feeding pause; for a sump and a Hamburg mat filter the cleaning interval is set in months."),
        "filter_matten": ("Filtermatten bzw. -kammern", "Bei mehr als einer wird reihum je eine gereinigt: Die Integration zeigt, welche dran ist, und merkt sich für jede das letzte Reinigungsdatum.", "Filter mats or chambers", "With more than one, they are cleaned in turn: the integration shows which one is next and remembers the last cleaning date of each."),
        **_geraet_felder("filterpumpe", "Filterpumpe", "Filter pump", "Schalter der Filterpumpe, z. B. von der Jebao-Integration.", "Switch of the filter pump, e.g. from the Jebao integration."),
        "filterpumpe_stufe": ("Pumpenleistung", "Optional, z. B. Geschwindigkeit der Jebao-Pumpe – wird im Dashboard angezeigt.", "Pump speed", "Optional, e.g. the speed of the Jebao pump – shown in the dashboard."),
        "filterpumpe_stoerungen": ("Störungsmelder", "Optional. Binärsensoren der Pumpe (z. B. Motor blockiert) – jede Störung wird gemeldet.", "Fault sensors", "Optional. Binary sensors of the pump (e.g. motor stall) – every fault is reported."),
        "pumpe_warnung_nach": ("Warnung, wenn aus seit", "Meldet, wenn die Pumpe so lange aus ist (außer bei Fütterungspause und Wartung). 0 = keine Warnung.", "Warn when off for", "Reports when the pump has been off this long (except feeding pause and maintenance). 0 = no warning."),
        "pumpe_wieder_an": ("Automatisch wieder einschalten", "Nach der Warnung die Pumpe selbst wieder einschalten.", "Switch on again automatically", "Switch the pump on again after the warning."),
        "wartung_pumpe_aus": ("Bei Wartung ausschalten", "Die Pumpe während der Wartung (Wasserwechsel) aus- und danach wieder einschalten.", "Switch off during maintenance", "Switch the pump off during maintenance (water change) and on again afterwards."),
    },
    "nachfuellen": {
        "nf_pumpe": ("Nachfüllpumpe", "Steckdose der Mini-Pumpe.", "Top-off pump", "Plug of the mini pump."),
        "nf_sensor": ("Wasserstandssensor", "Schwimmerschalter oder optischer Sensor am gewünschten Wasserstand.", "Water level sensor", "Float switch or optical sensor at the desired water level."),
        "nf_niedrig_bei": ("Wasser fehlt, wenn der Sensor meldet", "Bitte vor dem Einschalten ausprobieren.", "Water is low when the sensor reports", "Please test before enabling."),
        "nf_sensor_hoch": ("Überlaufschutz (zweiter Sensor)", "Optional, etwas über dem Sollstand. Meldet er „zu hoch“, stoppt die Pumpe sofort.", "Overflow protection (second sensor)", "Optional, slightly above the target level. When it reports “too high” the pump stops immediately."),
        "nf_hoch_bei": ("Zu hoch, wenn der Überlaufschutz meldet", "Bitte vor dem Einschalten ausprobieren.", "Too high when the overflow sensor reports", "Please test before enabling."),
        "nf_foerdermenge": ("Fördermenge der Pumpe", "Liter pro Stunde. Damit wird die nachgefüllte Menge berechnet. 0 = unbekannt.", "Pump flow rate", "Litres per hour, used to calculate the topped-off amount. 0 = unknown."),
        "nf_menge": ("Höchstmenge je Nachfüllung", "Liter. Ergibt mit der Fördermenge eine Laufzeitgrenze. 0 = nur Höchstlaufzeit.", "Maximum amount per top-off", "Litres. Together with the flow rate this gives a runtime limit. 0 = maximum runtime only."),
        "nf_max_laufzeit": ("Höchstlaufzeit je Nachfüllung", "Sekunden. Meldet der Sensor danach noch zu wenig Wasser, wird gesperrt (Vorrat leer? Sensor defekt?).", "Maximum runtime per top-off", "Seconds. If the sensor still reports low water afterwards, the top-off is locked (reservoir empty? sensor broken?)."),
        "nf_verzoegerung": ("Verzögerung", "Sekunden, die der Sensor ununterbrochen „zu wenig“ melden muss (filtert Wellen).", "Delay", "Seconds the sensor must report “low” without interruption (filters waves)."),
        "nf_nachlauf": ("Nachlauf", "Sekunden, die die Pumpe weiterläuft, nachdem der Sensor wieder genug meldet. 0 = sofort aus.", "Overrun", "Seconds the pump keeps running after the sensor reports enough again. 0 = stop immediately."),
        "nf_pause": ("Pause zwischen zwei Nachfüllungen", "Minuten.", "Pause between top-offs", "Minutes."),
        "nf_max_laeufe": ("Höchstens Nachfüllungen pro Tag", "Mehr sperrt die Automatik (Leck?). 0 = unbegrenzt.", "Maximum top-offs per day", "More locks the top-off (leak?). 0 = unlimited."),
        "nf_max_liter": ("Höchstens Liter pro Tag", "Nur mit Fördermenge. 0 = unbegrenzt.", "Maximum litres per day", "Only with flow rate. 0 = unlimited."),
        "nf_vorrat": ("Vorratsbehälter", "Liter im Vorratsbehälter – Warnung bei 20 %. 0 = nicht überwachen.", "Reservoir", "Litres in the reservoir – warning at 20 %. 0 = do not monitor."),
    },
    "leckage": {
        "leck_sensoren": ("Leckagemelder", "Binärsensoren, die bei Wasser „ein“ melden.", "Leak sensors", "Binary sensors that report “on” when wet."),
        "leck_ausschalten": ("Bei Leckage ausschalten", "Z. B. die Filterpumpe bei einem Außenfilter, damit nicht weiter Wasser ausläuft.", "Switch off on leak", "E.g. the filter pump with an external filter so no more water leaks."),
    },
    "sicherheit": {
        "plausibel_min": ("Plausibel ab", "Werte darunter werden verworfen (z. B. 0 °C bei Sensorfehlern).", "Plausible from", "Lower readings are discarded (e.g. 0 °C on sensor errors)."),
        "plausibel_max": ("Plausibel bis", "Werte darüber werden verworfen (z. B. 45 °C oder 85 °C).", "Plausible up to", "Higher readings are discarded (e.g. 45 °C or 85 °C)."),
        "max_sprung": ("Größter Sprung ohne Bestätigung", "Springt die Temperatur weiter, wird ein neuer Wert angefordert und der Sprung erst übernommen, wenn ein zweiter Messwert ihn bestätigt oder er 10 Minuten bestehen bleibt.", "Largest jump without confirmation", "If the temperature jumps further, a new reading is requested and the jump is only accepted when a second reading confirms it or it persists for 10 minutes."),
        "ausfall_nach": ("Sensorausfall nach", "Liefert kein Sensor so lange einen gültigen Wert, werden Heizstab und Kühlung ausgeschaltet (Logeintrag und Benachrichtigung).", "Sensor failure after", "If no sensor delivers a valid reading for this long, heater and cooling are switched off (log entry and notification)."),
        "veraltet_nach": ("Messwert veraltet nach", "Kommt so lange kein neuer Messwert, gilt der Sensor als ausgefallen. 0 = aus – empfohlen für Sensoren, die nur bei Änderungen melden (z. B. Tuya).", "Reading stale after", "If no new reading arrives for this long the sensor counts as failed. 0 = off – recommended for sensors that only report changes (e.g. Tuya)."),
        "max_abweichung": ("Größte Abweichung der beiden Sensoren", "Nur mit zweitem Sensor: größere Abweichung wird gemeldet.", "Largest difference between both sensors", "Only with a second sensor: larger differences are reported."),
        "raum_abweichung": ("Größte Abweichung zur Raumtemperatur", "Nur mit Raumsensor. 0 = nicht prüfen.", "Largest difference to room temperature", "Only with a room sensor. 0 = do not check."),
        "sperrzeit": ("Wechselsperre", "So lange nach dem Heizen wird nicht gekühlt und umgekehrt (außer jenseits des Alarmabstands).", "Changeover lock", "No cooling for this long after heating and vice versa (except beyond the alarm distance)."),
        "alarm_abstand": ("Alarm ab Abstand", "Temperaturalarm, wenn das Wasser so weit unter der Mindest- oder über der Höchsttemperatur liegt.", "Alarm distance", "Temperature alarm when the water is this far below the minimum or above the maximum."),
        "erreichbar_melden_nach": ("Nicht erreichbar melden nach", "Benachrichtigung, wenn ein beteiligtes Gerät so lange nicht erreichbar ist. 0 = nicht melden.", "Report unreachable after", "Notification when an involved device has been unreachable this long. 0 = do not report."),
    },
    "benachrichtigung": {
        "strompreis_entitaet": ("Strompreis aus Entität", "Optional, z. B. der Preis aus dem Energie-Dashboard (€/kWh oder ct/kWh). Ohne Entität gilt der feste Preis aus dem Dashboard.", "Electricity price from entity", "Optional, e.g. the price from the energy dashboard (€/kWh or ct/kWh). Without an entity the fixed price from the dashboard applies."),
        "gesamt_zaehler": ("Zähler des ganzen Aquariums", "Optional, z. B. die Messsteckdose, an der das ganze Aquarium hängt (kWh oder W). Dann zählen „Gesamt“-Verbrauch und -Kosten diesen Zähler statt der Summe der einzelnen Geräte.", "Meter of the whole aquarium", "Optional, e.g. the metering plug the whole aquarium is connected to (kWh or W). The “total” consumption and costs then count this meter instead of the sum of the individual devices."),
        "benachrichtigen": ("Benachrichtigen über", "Wer Alarme und Erinnerungen bekommt.", "Notify via", "Who receives alarms and reminders."),
        "erinnerung_uhrzeit": ("Uhrzeit für Erinnerungen", "Zu dieser Uhrzeit kommen Erinnerungen zur Filterreinigung.", "Time for reminders", "Filter cleaning reminders are sent at this time."),
        "vorwarnung_tage": ("Filter: Vorwarnung Tage vorher", "0 = nur am Fälligkeitstag.", "Filter: early warning days before", "0 = only on the due date."),
    },
}

DUENGER_FELDER = {
    "name": ("Name", "Z. B. Eisen, NPK, Kalium.", "Name", "E.g. iron, NPK, potassium."),
    "rest": ("Restmenge (Sensor)", "Optional, z. B. „Pumpe 1 Restmenge“ der Dosierpumpe.", "Remaining amount (sensor)", "Optional, e.g. “Pump 1 remaining” of the dosing pump."),
    "menge": ("Dosierte Menge (Zähler)", "Optional. Zähler der dosierten Menge in ml (gesamt oder heute) – für Verbrauch pro Tag, letzte Dosierung und Diagramme.", "Dosed amount (counter)", "Optional. Counter of the dosed amount in ml (total or today) – for daily use, last dose and charts."),
    "behaelter": ("Behältergröße", "Milliliter. Für den Füllstand in % und die Berechnung ohne Restmengen-Sensor. 0 = unbekannt.", "Container size", "Millilitres. For the level in % and the calculation without a remaining-amount sensor. 0 = unknown."),
    "warnung": ("Nachfüllmeldung unter", "Prozent Füllstand.", "Refill notice below", "Percent level."),
}

SEITEN = {
    "temperatur": ("Wassertemperatur", "Water temperature", "", ""),
    "heizen_kuehlen": (
        "Heizstab und Kühlung", "Heater and cooling",
        "Die Regelung hält das Wasser zwischen Mindest- und Höchsttemperatur (im Dashboard einstellbar). Heizstab und Kühlung laufen nie gleichzeitig.",
        "Control keeps the water between minimum and maximum temperature (set in the dashboard). Heater and cooling never run at the same time.",
    ),
    "beleuchtung": (
        "Beleuchtung und Lichtplanung", "Lighting and light schedule",
        "Die Lichtautomatik ist nach dem Einrichten aus – schalte sie im Dashboard ein, wenn die Integration das Licht steuern soll (z. B. statt der eingebauten Zeitschaltung). Den Lichtplan trägst du im Dashboard ein, getrennt für Werktag und Wochenende, mit beliebig vielen Zeiten: „06:00–13:00, 15:00–23:30“. Gedimmt wird immer – morgens und abends mit Sonnenauf- und -untergang, dazwischen mit der Dimmzeit.",
        "The light automation is off after setup – switch it on in the dashboard if the integration should control the light (e.g. instead of a built-in timer). Enter the light schedule in the dashboard, separately for workdays and weekends, with as many times as you like: “06:00–13:00, 15:00–23:30”. The light always dims – with sunrise and sunset in the morning and evening, with the dimming time in between.",
    ),
    "co2": (
        "CO2", "CO2",
        "Die CO2-Automatik ist nach dem Einrichten aus. Schalte eine bestehende CO2-Automation vorher ab, damit nicht beide schalten.",
        "The CO2 automation is off after setup. Disable an existing CO2 automation first so they do not both switch.",
    ),
    "filterpumpe": (
        "Filter und Pumpe", "Filter and pump",
        "Beim Filterbecken entfällt die Fütterungspause: Steht die Pumpe, zieht der Überlaufschacht die Oberfläche samt Futter ins Becken, bis der Notüberlauf erreicht ist.",
        "A sump has no feeding pause: when the pump stops, the overflow pulls the surface with the food into the sump until the emergency overflow level is reached.",
    ),
    "nachfuellen": (
        "Nachfüllautomatik", "Auto top-off",
        "Startet ausgeschaltet. Prüfe zuerst, ob der Sensor bei fehlendem Wasser wirklich den eingestellten Zustand meldet, und schalte die Automatik dann im Dashboard ein. Sicherungen: Höchstlaufzeit, Pause, Tageshöchstmenge, Überlaufschutz, Leckage – jede sperrt, bis du entsperrst.",
        "Starts switched off. First check that the sensor really reports the configured state when water is low, then switch the automation on in the dashboard. Safeguards: maximum runtime, pause, daily maximum, overflow protection, leak – each locks until you unlock.",
    ),
    "leckage": (
        "Leckagemelder", "Leak sensors",
        "Meldet ein Melder Wasser, kommt sofort eine Benachrichtigung, die Nachfüllautomatik wird gesperrt und die gewählten Geräte gehen aus – bis du den Alarm quittierst.",
        "When a sensor detects water you get a notification immediately, the top-off is locked and the selected devices switch off – until you acknowledge the alarm.",
    ),
    "duenger": (
        "Dünger", "Fertilizer",
        "Bis zu vier Dünger. Mit Restmengen-Sensor (z. B. von der Dosierpumpe) wird dessen Wert genutzt; sonst berechnet die Integration den Füllstand aus Behältergröße und dosierter Menge.",
        "Up to four fertilizers. With a remaining-amount sensor (e.g. from the dosing pump) its value is used; otherwise the integration calculates the level from container size and dosed amount.",
    ),
    "sicherheit": ("Plausibilität und Sicherheit", "Plausibility and safety", "", ""),
    "benachrichtigung": ("Strompreis und Benachrichtigung", "Electricity price and notifications", "", ""),
}

MENU = {
    "temperatur": ("Wassertemperatur", "Water temperature"),
    "heizen_kuehlen": ("Heizstab und Kühlung", "Heater and cooling"),
    "beleuchtung": ("Beleuchtung und Lichtplanung", "Lighting and light schedule"),
    "co2": ("CO2", "CO2"),
    "filterpumpe": ("Filter und Pumpe", "Filter and pump"),
    "nachfuellen": ("Nachfüllautomatik", "Auto top-off"),
    "leckage": ("Leckagemelder", "Leak sensors"),
    "duenger": ("Dünger", "Fertilizer"),
    "sicherheit": ("Plausibilität und Sicherheit", "Plausibility and safety"),
    "benachrichtigung": ("Strompreis und Benachrichtigung", "Electricity price and notifications"),
}

FEHLER = {
    "gleicher_sensor": ("Bitte einen anderen Sensor wählen.", "Please choose a different sensor."),
    "gleiche_steckdose": ("Diese Steckdose ist schon einem anderen Gerät zugeordnet.", "This plug is already assigned to another device."),
    "schon_verwendet": ("Diese Steckdose steuert schon ein anderes Aquarium.", "This plug already controls another aquarium."),
    "gleicher_zaehler": ("Dieser Stromzähler ist schon einem anderen Gerät zugeordnet – sonst würde doppelt gezählt.", "This energy meter is already assigned to another device – it would be counted twice."),
    "sensor_fehlt": ("Ohne Wasserstandssensor kann nicht nachgefüllt werden.", "Topping off needs a water level sensor."),
    "bereich_ungueltig": ("Der Bereich muss mindestens 5 K breit sein.", "The range must be at least 5 K wide."),
}

AUSNAHMEN = {
    "abstand_zu_klein": (
        "Zu wenig Abstand zwischen Mindest- ({minimum} °C) und Höchsttemperatur ({maximum} °C): Dazwischen müssen beide Hysteresen und 0,5 K Totzone passen – die Höchsttemperatur muss mindestens {noetig} °C sein.",
        "Not enough distance between minimum ({minimum} °C) and maximum ({maximum} °C): both hystereses plus a 0.5 K dead band must fit in between – the maximum must be at least {noetig} °C.",
    ),
    "nicht_eingerichtet": ("{geraet} ist nicht eingerichtet.", "{geraet} is not set up."),
    "leck_noch_nass": ("Leckmelder melden noch Wasser: {sensoren}.", "Leak sensors still report water: {sensoren}."),
    "leck_aktiv": ("Bitte zuerst den Leckalarm quittieren.", "Please acknowledge the leak alarm first."),
    "nf_gesperrt": ("Die Nachfüllautomatik ist gesperrt – erst prüfen und entsperren.", "The top-off is locked – check and unlock it first."),
    "plan_ungueltig": ("„{teil}“ verstehe ich nicht. Schreibe die Zeiten so: 06:00–13:00, 15:00–23:30 (SA/SU = Sonnenauf-/-untergang, leer = aus).", "Cannot read “{teil}”. Write the times like this: 06:00–13:00, 15:00–23:30 (SA/SU = sunrise/sunset, empty = off)."),
    "ww_nichts_gewaehlt": ("Bitte zuerst oben einen Wasserwechsel aus der Liste wählen.", "Please select a water change from the list first."),
}

SELEKTOREN = {
    "zeitquelle": {
        "uhrzeit": ("Feste Uhrzeiten (Werktag/Wochenende)", "Fixed times (workday/weekend)"),
        "sonne": ("Echter Sonnenauf- und -untergang", "Real sunrise and sunset"),
    },
    "co2_modus": {
        "licht": ("An die Lichtzeiten gekoppelt", "Coupled to the light times"),
        "zeitplan": ("Eigener Zeitplan", "Own schedule"),
    },
    "sensorzustand": {"an": ("Ein", "On"), "aus": ("Aus", "Off")},
    "filterart": {
        "aussenfilter": ("Außenfilter", "Canister filter"),
        "innenfilter": ("Innenfilter", "Internal filter"),
        "filterbecken": ("Filterbecken (mit Überlaufschacht)", "Sump (with overflow)"),
        "rucksackfilter": ("Rucksackfilter", "Hang-on filter"),
        "mattenfilter": ("Hamburger Mattenfilter", "Hamburg mat filter"),
        "sonstiger": ("Anderer Filter", "Other filter"),
    },
    "geraete": {
        "heizstab": ("Heizstab", "Heater"),
        "kuehlung": ("Kühlung", "Cooling"),
        "filterpumpe": ("Filterpumpe", "Filter pump"),
        "beleuchtung": ("Beleuchtung", "Lighting"),
        "co2": ("CO2", "CO2"),
    },
}


# ----------------------------------------------------------------------
# Erzeugen


def _seite(seite: str, sprache: int, mit_name: bool = False) -> dict[str, Any]:
    titel_de, titel_en, text_de, text_en = SEITEN[seite]
    eintrag: dict[str, Any] = {"title": titel_de if sprache == 0 else titel_en}
    beschreibung = text_de if sprache == 0 else text_en
    if seite == "temperatur" and mit_name:
        eintrag["title"] = "Aquarium und Wassertemperatur" if sprache == 0 else "Aquarium and water temperature"
        beschreibung = (
            "Im nächsten Schritt kannst du im Menü Steckdosen, Licht, CO2, Pumpe, Nachfüllung, Leckmelder und Dünger einrichten – alles außer dem Temperatursensor ist optional."
            if sprache == 0
            else "In the next step you can set up plugs, light, CO2, pump, top-off, leak sensors and fertilizer from the menu – everything except the temperature sensor is optional."
        )
    if beschreibung:
        eintrag["description"] = beschreibung
    if seite == "duenger":
        eintrag["sections"] = {
            f"kanal_{k}": {
                "name": f"Dünger {k}" if sprache == 0 else f"Fertilizer {k}",
                "data": {f: werte[sprache * 2] for f, werte in DUENGER_FELDER.items()},
                "data_description": {f: werte[sprache * 2 + 1] for f, werte in DUENGER_FELDER.items()},
            }
            for k in (1, 2, 3, 4)
        }
        return eintrag
    felder = FELDER[seite]
    daten = {f: werte[sprache * 2] for f, werte in felder.items()}
    beschreibungen = {f: werte[sprache * 2 + 1] for f, werte in felder.items() if werte[sprache * 2 + 1]}
    if mit_name:
        daten = {"name": "Name", **daten}
        beschreibungen = {
            "name": "Name des Geräts in Home Assistant, z. B. Aquarium." if sprache == 0 else "Device name in Home Assistant, e.g. Aquarium.",
            **beschreibungen,
        }
    eintrag["data"] = daten
    eintrag["data_description"] = beschreibungen
    return eintrag


def _menue(sprache: int, optionen: list[str], titel: tuple[str, str], text: tuple[str, str]) -> dict[str, Any]:
    beschriftung = {
        "fertig": ("Fertig – Aquarium anlegen", "Done – create aquarium"),
        "speichern": ("Speichern", "Save"),
    }
    return {
        "title": titel[sprache],
        "description": text[sprache],
        "menu_options": {o: (MENU.get(o) or beschriftung[o])[sprache] for o in optionen},
    }


def _entitaeten(sprache: int) -> dict[str, Any]:
    entitaet: dict[str, Any] = {"sensor": {}, "binary_sensor": {}, "select": {}, "number": {}, "switch": {}, "button": {}, "date": {}, "text": {}}
    for key, (de, en, _sym, zustaende) in SENSOREN.items():
        eintrag: dict[str, Any] = {"name": de if sprache == 0 else en}
        if zustaende:
            eintrag["state"] = {z: werte[sprache] for z, werte in zustaende.items()}
        if key == "status":
            gruende = {g: werte[sprache] for g, werte in GRUENDE.items()}
            namen = {
                "grund": ("Grund", "Reason"),
                "grund_heizstab": ("Grund Heizstab", "Reason heater"),
                "grund_kuehlung": ("Grund Kühlung", "Reason cooling"),
            }
            eintrag["state_attributes"] = {
                attr: {"name": name[sprache], "state": gruende} for attr, name in namen.items()
            }
        entitaet["sensor"][key] = eintrag
    for key, (de, en, _a, _b) in BINAER.items():
        entitaet["binary_sensor"][key] = {"name": de if sprache == 0 else en}
    for key, (de, en) in AUSWAHL.items():
        entitaet["select"][key] = {
            "name": de if sprache == 0 else en,
            "state": {m: werte[sprache] for m, werte in MODUS.items()},
        }
    for key, (de, en, _sym) in AUSWAHL_FREI.items():
        entitaet["select"][key] = {"name": de if sprache == 0 else en}
    for key, (de, en, _sym) in ZAHLEN.items():
        entitaet["number"][key] = {"name": de if sprache == 0 else en}
    for key, (de, en, _a, _b) in SCHALTER.items():
        entitaet["switch"][key] = {"name": de if sprache == 0 else en}
    for key, (de, en, _sym) in TASTEN.items():
        entitaet["button"][key] = {"name": de if sprache == 0 else en}
    for key, (de, en, _sym) in DATEN.items():
        entitaet["date"][key] = {"name": de if sprache == 0 else en}
    for key, (de, en, _sym) in PLAENE.items():
        entitaet["text"][key] = {"name": de if sprache == 0 else en}
    return entitaet


def uebersetzung(sprache: int) -> dict[str, Any]:
    """Übersetzungsdatei (0 = deutsch, 1 = englisch)."""
    seiten_config = {"user": _seite("temperatur", sprache, mit_name=True)}
    seiten_optionen: dict[str, Any] = {}
    for seite in MENU:
        if seite != "temperatur":
            seiten_config[seite] = _seite(seite, sprache)
        seiten_optionen[seite] = _seite(seite, sprache)
    seiten_config["menu"] = _menue(
        sprache,
        [s for s in MENU if s != "temperatur"] + ["fertig"],
        ("Was möchtest du einrichten?", "What would you like to set up?"),
        (
            "Alle Seiten sind optional und lassen sich später unter „Konfigurieren“ ändern.",
            "All pages are optional and can be changed later via “Configure”.",
        ),
    )
    seiten_optionen["init"] = _menue(
        sprache,
        [*MENU, "speichern"],
        ("Einstellungen", "Settings"),
        ("Seite wählen – erst „Speichern“ übernimmt alle Änderungen.", "Choose a page – “Save” applies all changes."),
    )
    fehler = {k: werte[sprache] for k, werte in FEHLER.items()}
    return {
        "config": {"step": seiten_config, "error": fehler},
        "options": {"step": seiten_optionen, "error": fehler},
        "selector": {
            name: {"options": {o: werte[sprache] for o, werte in optionen.items()}}
            for name, optionen in SELEKTOREN.items()
        },
        "entity": _entitaeten(sprache),
        "exceptions": {k: {"message": werte[sprache]} for k, werte in AUSNAHMEN.items()},
    }


def symbole() -> dict[str, Any]:
    """icons.json."""
    entitaet: dict[str, Any] = {"sensor": {}, "binary_sensor": {}, "select": {}, "number": {}, "switch": {}, "button": {}, "date": {}, "text": {}}
    for key, (_de, _en, sym, zustaende) in SENSOREN.items():
        eintrag: dict[str, Any] = {"default": sym}
        if zustaende:
            eintrag["state"] = {z: werte[2] for z, werte in zustaende.items()}
        entitaet["sensor"][key] = eintrag
    for key, (_de, _en, an, aus) in BINAER.items():
        entitaet["binary_sensor"][key] = {"default": aus, "state": {"on": an}}
    for key in AUSWAHL:
        entitaet["select"][key] = {
            "default": "mdi:robot-outline",
            "state": {m: werte[2] for m, werte in MODUS.items()},
        }
    for key, (_de, _en, sym) in AUSWAHL_FREI.items():
        entitaet["select"][key] = {"default": sym}
    for key, (_de, _en, sym) in ZAHLEN.items():
        entitaet["number"][key] = {"default": sym}
    for key, (_de, _en, an, aus) in SCHALTER.items():
        entitaet["switch"][key] = {"default": an, "state": {"off": aus}}
    for key, (_de, _en, sym) in TASTEN.items():
        entitaet["button"][key] = {"default": sym}
    for key, (_de, _en, sym) in DATEN.items():
        entitaet["date"][key] = {"default": sym}
    for key, (_de, _en, sym) in PLAENE.items():
        entitaet["text"][key] = {"default": sym}
    return {"entity": entitaet}


def dateien() -> dict[Path, str]:
    """Inhalt aller erzeugten Dateien."""
    def als_text(daten: Any) -> str:
        return json.dumps(daten, ensure_ascii=False, indent=2) + "\n"

    return {
        ORDNER / "translations" / "de.json": als_text(uebersetzung(0)),
        ORDNER / "translations" / "en.json": als_text(uebersetzung(1)),
        ORDNER / "icons.json": als_text(symbole()),
    }


if __name__ == "__main__":
    for pfad, inhalt in dateien().items():
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")
        print(f"geschrieben: {pfad.relative_to(ORDNER.parents[1])}")
