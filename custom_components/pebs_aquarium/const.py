"""Konstanten der peBs Aquarium-Automatik."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Final

DOMAIN: Final = "pebs_aquarium"
VERSION: Final = "1.5.0"
DEFAULT_NAME: Final = "Aquarium"
HERSTELLER: Final = "peBs"
MODELL: Final = "Aquarium-Automatik"

# ----------------------------------------------------------------------
# Verbraucher mit Steckdose, Stromzähler und Nennleistung

HEIZSTAB: Final = "heizstab"
KUEHLUNG: Final = "kuehlung"
LICHT: Final = "beleuchtung"
PUMPE: Final = "filterpumpe"
CO2: Final = "co2"
GERAETE: Final = (HEIZSTAB, KUEHLUNG, LICHT, PUMPE, CO2)
GESAMT: Final = "gesamt"
VERBRAUCHER: Final = (*GERAETE, GESAMT)
#: Geräte, die bei Leckage ausgeschaltet werden können.
LECK_GERAETE: Final = (HEIZSTAB, KUEHLUNG, PUMPE, LICHT, CO2)

PERIODEN: Final = ("stunde", "tag", "monat", "jahr")
DUENGER_KANAELE: Final = (1, 2, 3, 4)


def conf_zaehler(geraet: str) -> str:
    """Optionsschlüssel des Stromzählers eines Geräts."""
    return f"{geraet}_zaehler"


def conf_watt(geraet: str) -> str:
    """Optionsschlüssel der Nennleistung eines Geräts."""
    return f"{geraet}_watt"


def conf_duenger(kanal: int, feld: str) -> str:
    """Optionsschlüssel eines Düngerkanals, z. B. ``duenger_1_name``."""
    return f"duenger_{kanal}_{feld}"


# ----------------------------------------------------------------------
# Optionen je Einstellungsseite

# Temperatur
CONF_TEMPERATUR: Final = "temperatur"
CONF_TEMPERATUR_2: Final = "temperatur_2"
CONF_RAUMTEMPERATUR: Final = "raumtemperatur"
CONF_LITER: Final = "liter"

# Beleuchtung
CONF_LICHT_DIMMBAR: Final = "licht_dimmbar"
CONF_LICHT_ZEITQUELLE: Final = "licht_zeitquelle"
CONF_LICHT_VERSATZ_AN: Final = "licht_versatz_an"
CONF_LICHT_VERSATZ_AUS: Final = "licht_versatz_aus"
CONF_WERKTAG_SENSOR: Final = "werktag_sensor"
#: Helligkeitsbefehl regelmäßig wiederholen (Sekunden, 0 = aus) – für Lampen, die ihn nur kurz übernehmen (Sunriser)
CONF_LICHT_WIEDERHOLEN: Final = "licht_wiederholen"
#: Sunriser: Lichtkurve in den Tagesplaner schreiben, damit der Sunriser selbst dimmt
CONF_LICHT_UEBERTRAGEN: Final = "licht_uebertragen"
ZEITQUELLE_UHRZEIT: Final = "uhrzeit"
ZEITQUELLE_SONNE: Final = "sonne"

# CO2
CONF_CO2_MODUS: Final = "co2_modus"
CONF_PH_SENSOR: Final = "ph_sensor"
CO2_MODUS_LICHT: Final = "licht"
CO2_MODUS_ZEITPLAN: Final = "zeitplan"

# Filter und Filterpumpe
CONF_FILTERART: Final = "filterart"
CONF_FILTER_MATTEN: Final = "filter_matten"
FILTER_AUSSEN: Final = "aussenfilter"
FILTER_INNEN: Final = "innenfilter"
FILTER_BECKEN: Final = "filterbecken"
FILTER_RUCKSACK: Final = "rucksackfilter"
FILTER_MATTE: Final = "mattenfilter"
FILTER_SONSTIGER: Final = "sonstiger"
FILTERARTEN: Final = (FILTER_AUSSEN, FILTER_INNEN, FILTER_BECKEN, FILTER_RUCKSACK, FILTER_MATTE, FILTER_SONSTIGER)
#: Keine Fütterungspause: Steht die Pumpe, zieht der Überlaufschacht die Oberfläche
#: samt Futter ins Filterbecken, bis der Notüberlauf erreicht ist.
OHNE_FUTTERPAUSE: Final = (FILTER_BECKEN,)
#: Lange Standzeit – Reinigungszyklus in Monaten statt Tagen.
FILTER_IN_MONATEN: Final = (FILTER_BECKEN, FILTER_MATTE)
MAX_FILTERMATTEN: Final = 12
CONF_PUMPE_STUFE: Final = "filterpumpe_stufe"
CONF_PUMPE_STOERUNGEN: Final = "filterpumpe_stoerungen"
CONF_PUMPE_WARNUNG_NACH: Final = "pumpe_warnung_nach"
CONF_PUMPE_WIEDER_AN: Final = "pumpe_wieder_an"
CONF_WARTUNG_PUMPE_AUS: Final = "wartung_pumpe_aus"

# Nachfüllautomatik
CONF_NF_PUMPE: Final = "nf_pumpe"
CONF_NF_SENSOR: Final = "nf_sensor"
CONF_NF_NIEDRIG_BEI: Final = "nf_niedrig_bei"
CONF_NF_SENSOR_HOCH: Final = "nf_sensor_hoch"
CONF_NF_HOCH_BEI: Final = "nf_hoch_bei"
CONF_NF_FOERDERMENGE: Final = "nf_foerdermenge"
CONF_NF_MENGE: Final = "nf_menge"
CONF_NF_MAX_LAUFZEIT: Final = "nf_max_laufzeit"
CONF_NF_VERZOEGERUNG: Final = "nf_verzoegerung"
CONF_NF_NACHLAUF: Final = "nf_nachlauf"
CONF_NF_PAUSE: Final = "nf_pause"
CONF_NF_MAX_LAEUFE: Final = "nf_max_laeufe"
CONF_NF_MAX_LITER: Final = "nf_max_liter"
CONF_NF_VORRAT: Final = "nf_vorrat"
SENSOR_AN: Final = "an"
SENSOR_AUS: Final = "aus"

# Leckage
CONF_LECK_SENSOREN: Final = "leck_sensoren"
CONF_LECK_AUSSCHALTEN: Final = "leck_ausschalten"

# Plausibilität und Sicherheit
CONF_PLAUSIBEL_MIN: Final = "plausibel_min"
CONF_PLAUSIBEL_MAX: Final = "plausibel_max"
CONF_MAX_SPRUNG: Final = "max_sprung"
CONF_AUSFALL_NACH: Final = "ausfall_nach"
CONF_VERALTET_NACH: Final = "veraltet_nach"
CONF_MAX_ABWEICHUNG: Final = "max_abweichung"
CONF_RAUM_ABWEICHUNG: Final = "raum_abweichung"
CONF_SPERRZEIT: Final = "sperrzeit"
CONF_ALARM_ABSTAND: Final = "alarm_abstand"
CONF_ERREICHBAR_MELDEN: Final = "erreichbar_melden_nach"

# Strompreis und Benachrichtigung
CONF_STROMPREIS_ENTITAET: Final = "strompreis_entitaet"
CONF_GESAMT_ZAEHLER: Final = "gesamt_zaehler"
CONF_BENACHRICHTIGEN: Final = "benachrichtigen"
CONF_ERINNERUNG_UHRZEIT: Final = "erinnerung_uhrzeit"
CONF_VORWARNUNG_TAGE: Final = "vorwarnung_tage"

DUENGER_FELDER: Final = ("name", "rest", "menge", "behaelter", "warnung")

#: Abschnitte je Einstellungsseite: Steuerung (was geschaltet wird), Sensoren (was gelesen wird),
#: Konfiguration (wie gearbeitet wird). Reihenfolge = Reihenfolge im Formular.
ABSCHNITT_NAMEN: Final = ("steuerung", "sensoren", "konfiguration")
ABSCHNITTE: Final[dict[str, dict[str, tuple[str, ...]]]] = {
    "temperatur": {
        "sensoren": (CONF_TEMPERATUR, CONF_TEMPERATUR_2, CONF_RAUMTEMPERATUR),
        "konfiguration": (
            CONF_LITER, CONF_SPERRZEIT, CONF_ALARM_ABSTAND, CONF_PLAUSIBEL_MIN, CONF_PLAUSIBEL_MAX,
            CONF_MAX_SPRUNG, CONF_AUSFALL_NACH, CONF_VERALTET_NACH, CONF_MAX_ABWEICHUNG, CONF_RAUM_ABWEICHUNG,
        ),
    },
    "heizen": {
        "steuerung": (HEIZSTAB,),
        "sensoren": (conf_zaehler(HEIZSTAB),),
        "konfiguration": (conf_watt(HEIZSTAB),),
    },
    "kuehlen": {
        "steuerung": (KUEHLUNG,),
        "sensoren": (conf_zaehler(KUEHLUNG),),
        "konfiguration": (conf_watt(KUEHLUNG),),
    },
    "beleuchtung": {
        "steuerung": (LICHT, CONF_LICHT_DIMMBAR),
        "sensoren": (conf_zaehler(LICHT), CONF_WERKTAG_SENSOR),
        "konfiguration": (
            conf_watt(LICHT), CONF_LICHT_ZEITQUELLE, CONF_LICHT_VERSATZ_AN, CONF_LICHT_VERSATZ_AUS,
            CONF_LICHT_UEBERTRAGEN, CONF_LICHT_WIEDERHOLEN,
        ),
    },
    "co2": {
        "steuerung": (CO2,),
        "sensoren": (conf_zaehler(CO2), CONF_PH_SENSOR),
        "konfiguration": (conf_watt(CO2), CONF_CO2_MODUS),
    },
    "filterpumpe": {
        "steuerung": (PUMPE, CONF_PUMPE_STUFE),
        "sensoren": (conf_zaehler(PUMPE), CONF_PUMPE_STOERUNGEN),
        "konfiguration": (CONF_FILTERART, conf_watt(PUMPE), CONF_PUMPE_WARNUNG_NACH, CONF_PUMPE_WIEDER_AN),
    },
    "wartung": {
        "konfiguration": (CONF_FILTER_MATTEN, CONF_WARTUNG_PUMPE_AUS, CONF_ERINNERUNG_UHRZEIT, CONF_VORWARNUNG_TAGE),
    },
    "nachfuellen": {
        "steuerung": (CONF_NF_PUMPE,),
        "sensoren": (CONF_NF_SENSOR, CONF_NF_NIEDRIG_BEI, CONF_NF_SENSOR_HOCH, CONF_NF_HOCH_BEI),
        "konfiguration": (
            CONF_NF_FOERDERMENGE, CONF_NF_MENGE, CONF_NF_MAX_LAUFZEIT, CONF_NF_VERZOEGERUNG, CONF_NF_NACHLAUF,
            CONF_NF_PAUSE, CONF_NF_MAX_LAEUFE, CONF_NF_MAX_LITER, CONF_NF_VORRAT,
        ),
    },
    "leckage": {
        "sensoren": (CONF_LECK_SENSOREN,),
        "konfiguration": (CONF_LECK_AUSSCHALTEN,),
    },
    "system": {
        "sensoren": (CONF_GESAMT_ZAEHLER, CONF_STROMPREIS_ENTITAET),
        "konfiguration": (CONF_BENACHRICHTIGEN, CONF_ERREICHBAR_MELDEN),
    },
}

#: Felder je Einstellungsseite (Reihenfolge = Reihenfolge im Formular).
SEITEN: Final[dict[str, tuple[str, ...]]] = {
    **{seite: tuple(f for teil in abschnitte.values() for f in teil) for seite, abschnitte in ABSCHNITTE.items()},
    "duenger": tuple(conf_duenger(k, f) for k in DUENGER_KANAELE for f in DUENGER_FELDER),
}

STANDARDWERTE: Final[dict[str, Any]] = {
    CONF_LITER: 0.0,
    **{conf_watt(geraet): 0.0 for geraet in GERAETE},
    CONF_LICHT_ZEITQUELLE: ZEITQUELLE_UHRZEIT,
    CONF_LICHT_VERSATZ_AN: 0.0,
    CONF_LICHT_VERSATZ_AUS: 0.0,
    CONF_LICHT_WIEDERHOLEN: 0.0,
    CONF_LICHT_UEBERTRAGEN: False,
    CONF_CO2_MODUS: CO2_MODUS_LICHT,
    CONF_FILTERART: FILTER_AUSSEN,
    CONF_FILTER_MATTEN: 1.0,
    CONF_PUMPE_WARNUNG_NACH: 30.0,
    CONF_PUMPE_WIEDER_AN: False,
    CONF_WARTUNG_PUMPE_AUS: False,
    CONF_NF_NIEDRIG_BEI: SENSOR_AN,
    CONF_NF_HOCH_BEI: SENSOR_AN,
    CONF_NF_FOERDERMENGE: 0.0,
    CONF_NF_MENGE: 0.0,
    CONF_NF_MAX_LAUFZEIT: 60.0,
    CONF_NF_VERZOEGERUNG: 30.0,
    CONF_NF_NACHLAUF: 0.0,
    CONF_NF_PAUSE: 60.0,
    CONF_NF_MAX_LAEUFE: 6.0,
    CONF_NF_MAX_LITER: 0.0,
    CONF_NF_VORRAT: 0.0,
    CONF_LECK_AUSSCHALTEN: [],
    **{conf_duenger(k, "behaelter"): 0.0 for k in DUENGER_KANAELE},
    **{conf_duenger(k, "warnung"): 20.0 for k in DUENGER_KANAELE},
    CONF_PLAUSIBEL_MIN: 10.0,
    CONF_PLAUSIBEL_MAX: 35.0,
    CONF_MAX_SPRUNG: 1.5,
    CONF_AUSFALL_NACH: 3.0,
    CONF_VERALTET_NACH: 0.0,
    CONF_MAX_ABWEICHUNG: 1.5,
    CONF_RAUM_ABWEICHUNG: 12.0,
    CONF_SPERRZEIT: 15.0,
    CONF_ALARM_ABSTAND: 1.0,
    CONF_ERREICHBAR_MELDEN: 5.0,
    CONF_ERINNERUNG_UHRZEIT: "18:00:00",
    CONF_VORWARNUNG_TAGE: 1.0,
}

# ----------------------------------------------------------------------
# Einstellungen, die im Dashboard verstellt werden (Zahl-, Zeit- und Schalter-Entitäten)

E_MIN: Final = "mindesttemperatur"
E_MAX: Final = "hoechsttemperatur"
E_HYST_HEIZEN: Final = "hysterese_heizen"
E_HYST_KUEHLEN: Final = "hysterese_kuehlen"
E_STROMPREIS: Final = "strompreis"
E_WARTUNG_DAUER: Final = "wartung_dauer"
E_FUTTERPAUSE_DAUER: Final = "futterpause_dauer"
E_FILTER_INTERVALL: Final = "filter_intervall"
E_FILTER_INTERVALL_MONATE: Final = "filter_intervall_monate"
E_LICHT_HELLIGKEIT: Final = "licht_helligkeit"
E_LICHT_AUFGANG: Final = "licht_sonnenaufgang"
E_LICHT_UNTERGANG: Final = "licht_sonnenuntergang"
E_LICHT_DIMMZEIT: Final = "licht_dimmzeit"
E_LICHT_HAND_DAUER: Final = "licht_hand_dauer"
E_LICHT_HAND_HELLIGKEIT: Final = "licht_hand_helligkeit"
E_CO2_VORLAUF: Final = "co2_vorlauf"
E_CO2_FRUEHER_AUS: Final = "co2_frueher_aus"
E_PH_ZIEL: Final = "ph_ziel"
E_PH_HYSTERESE: Final = "ph_hysterese"
E_PH_ALARM: Final = "ph_alarm_unter"
E_WW_PROZENT: Final = "wasserwechsel_prozent"
E_WW_INTERVALL: Final = "wasserwechsel_intervall"

EINSTELLUNGEN_STANDARD: Final[dict[str, float]] = {
    E_MIN: 24.0,
    E_MAX: 26.0,
    E_HYST_HEIZEN: 0.3,
    E_HYST_KUEHLEN: 0.3,
    E_STROMPREIS: 0.30,
    E_WARTUNG_DAUER: 60.0,
    E_FUTTERPAUSE_DAUER: 10.0,
    E_FILTER_INTERVALL: 28.0,
    E_FILTER_INTERVALL_MONATE: 6.0,
    E_LICHT_HELLIGKEIT: 100.0,
    E_LICHT_AUFGANG: 30.0,
    E_LICHT_UNTERGANG: 30.0,
    E_LICHT_DIMMZEIT: 10.0,
    E_LICHT_HAND_DAUER: 60.0,
    E_LICHT_HAND_HELLIGKEIT: 100.0,
    E_CO2_VORLAUF: 60.0,
    E_CO2_FRUEHER_AUS: 60.0,
    E_PH_ZIEL: 6.8,
    E_PH_HYSTERESE: 0.1,
    E_PH_ALARM: 6.2,
    E_WW_PROZENT: 30.0,
    E_WW_INTERVALL: 0.0,
}

Z_LICHT_AN_WERKTAG: Final = "licht_an_werktag"
Z_LICHT_AUS_WERKTAG: Final = "licht_aus_werktag"
Z_LICHT_AN_WOCHENENDE: Final = "licht_an_wochenende"
Z_LICHT_AUS_WOCHENENDE: Final = "licht_aus_wochenende"
Z_CO2_AN_WERKTAG: Final = "co2_an_werktag"
Z_CO2_AUS_WERKTAG: Final = "co2_aus_werktag"
Z_CO2_AN_WOCHENENDE: Final = "co2_an_wochenende"
Z_CO2_AUS_WOCHENENDE: Final = "co2_aus_wochenende"
Z_LICHT_PAUSE_VON: Final = "licht_pause_von"
Z_LICHT_PAUSE_BIS: Final = "licht_pause_bis"
Z_CO2_PAUSE_VON: Final = "co2_pause_von"
Z_CO2_PAUSE_BIS: Final = "co2_pause_bis"

ZEITEN_STANDARD: Final[dict[str, str]] = {
    Z_LICHT_AN_WERKTAG: "11:00:00",
    Z_LICHT_AUS_WERKTAG: "20:00:00",
    Z_LICHT_AN_WOCHENENDE: "10:00:00",
    Z_LICHT_AUS_WOCHENENDE: "21:00:00",
    Z_CO2_AN_WERKTAG: "10:00:00",
    Z_CO2_AUS_WERKTAG: "19:00:00",
    Z_CO2_AN_WOCHENENDE: "09:00:00",
    Z_CO2_AUS_WOCHENENDE: "20:00:00",
    # Frühere Einstellung (Uhrzeiten mit einer Mittagspause) – nur noch zum Übernehmen in die Pläne.
    # Gleiche Uhrzeit für Beginn und Ende = keine Mittagspause
    Z_LICHT_PAUSE_VON: "13:00:00",
    Z_LICHT_PAUSE_BIS: "13:00:00",
    Z_CO2_PAUSE_VON: "13:00:00",
    Z_CO2_PAUSE_BIS: "13:00:00",
}

# Licht- und CO2-Pläne als Text: beliebig viele Zeiten je Tag („06:00–13:00, 15:00–23:30“)
P_LICHT_WERKTAG: Final = "lichtplan_werktag"
P_LICHT_WOCHENENDE: Final = "lichtplan_wochenende"
P_CO2_WERKTAG: Final = "co2_plan_werktag"
P_CO2_WOCHENENDE: Final = "co2_plan_wochenende"
PLAENE_STANDARD: Final[dict[str, str]] = {
    P_LICHT_WERKTAG: "11:00–20:00",
    P_LICHT_WOCHENENDE: "10:00–21:00",
    P_CO2_WERKTAG: "10:00–19:00",
    P_CO2_WOCHENENDE: "09:00–20:00",
}
#: Standard bei Licht nach dem echten Sonnenstand
PLAN_SONNE: Final = "SA–SU"

S_LICHTAUTOMATIK: Final = "lichtautomatik"
S_CO2_AUTOMATIK: Final = "co2_automatik"
S_NACHFUELLAUTOMATIK: Final = "nachfuellautomatik"
#: Alle dimmbaren Lampen mit derselben Helligkeit (aus = eigene Helligkeit je Lampe)
S_LICHT_GLEICH: Final = "licht_alle_gleich"
SCHALTER_STANDARD: Final[dict[str, bool]] = {
    S_LICHTAUTOMATIK: False,
    S_CO2_AUTOMATIK: False,
    S_NACHFUELLAUTOMATIK: False,
    S_LICHT_GLEICH: True,
}

# ----------------------------------------------------------------------
# Feste Werte

#: Mindestabstand zwischen „Heizen aus“ und „Kühlen ab“ (Kelvin).
TOTZONE: Final = 0.5
#: Ein Temperatursprung gilt nach dieser Zeit ohne Widerspruch als bestätigt.
BESTAETIGUNG: Final = timedelta(minutes=10)
#: So nah muss ein zweiter Messwert am verdächtigen Wert liegen, um ihn zu bestätigen.
BESTAETIGUNG_TOLERANZ: Final = 0.5
#: Gleicher Schaltbefehl wird frühestens nach dieser Zeit wiederholt.
SCHALT_WIEDERHOLUNG: Final = timedelta(seconds=30)
#: Für die Nachfüllpumpe kürzer – sie muss sicher ausgehen.
SCHALT_WIEDERHOLUNG_NF: Final = timedelta(seconds=5)
#: Takt für Energiezählung, Zeitabläufe und Erinnerungen (Sekunden).
TAKT_S: Final = 60.0
#: Sunriser: Eine Helligkeit aus Home Assistant hält er nur ca. 60 s – bei Abweichungen vom Plan so oft neu senden.
HALTEN_SUNRISER: Final = timedelta(seconds=30)
#: Sunriser: Kurve und Betriebsart spätestens so oft mit dem Gerät abgleichen (auch ohne Änderung).
SUNRISER_ABGLEICH: Final = timedelta(minutes=10)
#: Sunriser: nach einem Fehler frühestens so spät erneut versuchen.
SUNRISER_NEUER_VERSUCH: Final = timedelta(minutes=5)
#: Ein Ausfall zählt erst ab dieser Dauer (kurze Aussetzer werden ignoriert).
AUSFALL_ZAEHLT_AB: Final = timedelta(seconds=30)
#: Mindestlaufzeit des Heizstabs, bevor seine Wirkung beurteilt wird.
HEIZ_PRUEFDAUER: Final = timedelta(minutes=60)
#: Anteil der berechneten Erwärmung, der mindestens erreicht werden muss.
HEIZ_MINDESTANTEIL: Final = 0.25
#: Angenommener Wirkungsgrad des Heizstabs für die Prognose ohne Lernwert.
HEIZ_WIRKUNGSGRAD: Final = 0.8
#: Größter plausibler Sprung eines Energiezählers (kWh) zwischen zwei Werten.
MAX_ZAEHLERSPRUNG_KWH: Final = 10.0
#: Größter plausibler Sprung eines Dünger-Zählers (ml) zwischen zwei Werten.
MAX_ZAEHLERSPRUNG_ML: Final = 500.0
#: Vorratsbehälter der Nachfüllung: Warnung unter diesem Anteil.
NF_VORRAT_WARNUNG: Final = 0.2

SPEICHER_VERSION: Final = 1
SPEICHER_VERZOEGERUNG_S: Final = 30.0
