"""Bereiche: Jede Entität gehört zu einem Untergerät (Temperatur, Heizen, Beleuchtung …).

So zeigt Home Assistant die Entitäten nach Gruppen geordnet – jede Gruppe ist ein
eigenes Gerät unter dem Aquarium, und auf dessen Seite stehen sie wie gewohnt
unterteilt in Steuerelemente, Sensoren und Konfiguration. Was zu keinem Bereich
gehört (Erreichbarkeit, Strompreis, Gesamtverbrauch), bleibt am Hauptgerät.
"""

from __future__ import annotations

SYSTEM = "system"

#: Bereich → (deutsch, englisch); Reihenfolge = Reihenfolge der Untergeräte
BEREICHE: dict[str, tuple[str, str]] = {
    "temperatur": ("Temperatur", "Temperature"),
    "heizen": ("Heizen", "Heating"),
    "kuehlen": ("Kühlen", "Cooling"),
    "beleuchtung": ("Beleuchtung", "Lighting"),
    "co2": ("CO2", "CO2"),
    "filterpumpe": ("Filter & Pumpe", "Filter & pump"),
    "wartung": ("Wartung", "Maintenance"),
    "duenger": ("Düngung", "Fertilizing"),
    "nachfuellen": ("Nachfüllen", "Top-off"),
    "leckage": ("Leckage", "Leak"),
}

#: Feste Zuordnungen (Schlüssel der Entität → Bereich)
_GENAU: dict[str, str] = {
    **dict.fromkeys(
        ("wassertemperatur", "status", "abkuehlrate", "minimum_erreicht", "sensorstoerung", "sensoren_uneinig",
         "temperaturalarm", "mindesttemperatur", "hoechsttemperatur"),
        "temperatur",
    ),
    **dict.fromkeys(("aufheizprognose", "aufheizrate", "heizung_unwirksam", "hysterese_heizen"), "heizen"),
    **dict.fromkeys(("kuehlrate", "hysterese_kuehlen"), "kuehlen"),
    "ph_alarm": "co2",
    **dict.fromkeys(("wartung", "wartung_dauer", "filter_gereinigt", "filter_zuletzt_gereinigt"), "wartung"),
    "wasserstand_niedrig": "nachfuellen",
}

#: Zuordnung nach Anfang des Schlüssels – die erste passende Regel gilt
_ANFANG: tuple[tuple[str, str], ...] = (
    ("heizstab", "heizen"),
    ("kuehlung", "kuehlen"),
    ("beleuchtung", "beleuchtung"),
    ("licht", "beleuchtung"),
    ("co2", "co2"),
    ("ph_", "co2"),
    ("filterpumpe", "filterpumpe"),
    ("futterpause", "filterpumpe"),
    ("filterreinigung", "wartung"),
    ("filter_intervall", "wartung"),
    ("filtermatte", "wartung"),
    ("wasserwechsel", "wartung"),
    ("duenger", "duenger"),
    ("nachfuell", "nachfuellen"),
    ("leckage", "leckage"),
)

#: Entitäten, die das Untergerät selbst darstellen (Name = Gerätename, z. B. „Aquarium Beleuchtung“)
HAUPTENTITAETEN: frozenset[tuple[str, str]] = frozenset({
    ("switch", "beleuchtung"),
    ("switch", "co2"),
    ("switch", "filterpumpe"),
    ("switch", "wartung"),
    ("binary_sensor", "leckage"),
})


def bereich_fuer(schluessel: str) -> str:
    """Bereich einer Entität nach ihrem Schlüssel (z. B. ``licht_dauer`` → ``beleuchtung``)."""
    if schluessel in _GENAU:
        return _GENAU[schluessel]
    for anfang, bereich in _ANFANG:
        if schluessel.startswith(anfang):
            return bereich
    return SYSTEM


def bereich_name(bereich: str, sprache: str) -> str:
    """Anzeigename eines Bereichs."""
    de, en = BEREICHE[bereich]
    return de if sprache == "de" else en
