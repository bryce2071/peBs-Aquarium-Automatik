"""Passen Texte, Symbole und Code zusammen?"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
from typing import Any

from conftest import aquarium

from custom_components.pebs_aquarium import binary_sensor, button, number, sensor, switch, texte
from custom_components.pebs_aquarium import text as plantext
from custom_components.pebs_aquarium.config_flow import MENU_SEITEN, SCHEMAS
from custom_components.pebs_aquarium.const import (
    ABSCHNITTE,
    DUENGER_FELDER,
    STANDARDWERTE,
    VERSION,
    PLAENE_STANDARD,
)
from custom_components.pebs_aquarium.nachfuellen import NfEnde, NfSperre, NfZustand
from custom_components.pebs_aquarium.temperatur import Grund, Modus, Status

WURZEL = Path(__file__).resolve().parents[1]
ORDNER = WURZEL / "custom_components" / "pebs_aquarium"
DE = json.loads((ORDNER / "translations" / "de.json").read_text(encoding="utf-8"))
EN = json.loads((ORDNER / "translations" / "en.json").read_text(encoding="utf-8"))
ICONS = json.loads((ORDNER / "icons.json").read_text(encoding="utf-8"))
QUELLTEXT = "\n".join(p.read_text(encoding="utf-8") for p in ORDNER.glob("*.py"))
sys.path.insert(0, str(WURZEL / "werkzeuge"))
import texte_erzeugen  # noqa: E402


def schluessel(baum: Any, pfad: str = "") -> set[str]:
    if not isinstance(baum, dict):
        return {pfad}
    ergebnis: set[str] = set()
    for name, wert in baum.items():
        ergebnis |= schluessel(wert, f"{pfad}/{name}")
    return ergebnis


def test_erzeugte_dateien_aktuell() -> None:
    for pfad, inhalt in texte_erzeugen.dateien().items():
        assert pfad.read_text(encoding="utf-8") == inhalt, f"{pfad.name} veraltet – werkzeuge/texte_erzeugen.py ausführen"


def test_deutsch_und_englisch_gleich_aufgebaut() -> None:
    assert schluessel(DE) == schluessel(EN)
    assert texte.TEXTE["de"].keys() == texte.TEXTE["en"].keys()


def test_seiten_vollstaendig_uebersetzt() -> None:
    hass = aquarium()
    for sprache in (DE, EN):
        assert set(sprache["config"]["step"]) == {"user", "menu", *(s for s in MENU_SEITEN if s != "temperatur")}
        assert set(sprache["options"]["step"]) == {"init", *MENU_SEITEN}
        assert set(sprache["options"]["step"]["init"]["menu_options"]) == {*MENU_SEITEN, "speichern"}
        for seite in MENU_SEITEN:
            schema = SCHEMAS[seite](hass, {**STANDARDWERTE, "benachrichtigen": ["notify.x"]}).schema
            eintrag = sprache["options"]["step"][seite]
            assert set(eintrag["sections"]) == {str(f) for f in schema}, seite
            if seite == "duenger":
                for abschnitt in eintrag["sections"].values():
                    assert set(abschnitt["data"]) == set(DUENGER_FELDER)
                continue
            for abschnitt, felder in ABSCHNITTE[seite].items():
                assert set(eintrag["sections"][abschnitt]["data"]) == set(felder), (seite, abschnitt)
                assert {str(f) for f in schema[abschnitt].schema.schema} == set(felder), (seite, abschnitt)
                assert eintrag["sections"][abschnitt]["name"]
        user = sprache["config"]["step"]["user"]
        assert set(user["data"]) == {"name"}
        assert set(user["sections"]) == set(ABSCHNITTE["temperatur"])


def test_fehler_ausnahmen_und_auswahlen() -> None:
    fehler = set(re.findall(r'"(gleicher_sensor|gleiche_steckdose|schon_verwendet|gleicher_zaehler|sensor_fehlt|bereich_ungueltig)"', QUELLTEXT))
    ausnahmen = set(re.findall(r'fehler\(\s*"([a-z_]+)"', QUELLTEXT))
    for sprache in (DE, EN):
        assert set(sprache["config"]["error"]) == fehler
        assert set(sprache["exceptions"]) == ausnahmen
        assert set(sprache["selector"]) == set(re.findall(r'_auswahl\(.*?,\s*"([a-z0-9_]+)"', QUELLTEXT))


def test_entitaeten_uebersetzt_und_mit_symbol() -> None:
    erwartet = {
        "sensor": sensor.alle_schluessel(),
        "binary_sensor": binary_sensor.alle_schluessel(),
        "button": button.alle_schluessel(),
        "switch": {b.key for b in switch.BESCHREIBUNGEN},
        "number": {b.key for b in number.BESCHREIBUNGEN} | {number.LAMPEN_SCHLUESSEL},
        "select": {"heizstab_modus", "kuehlung_modus", "wasserwechsel_eintrag"},
        "date": {"filter_zuletzt_gereinigt", "filtermatte_gereinigt", "wasserwechsel_datum"},
        "text": set(PLAENE_STANDARD),
    }
    assert set(plantext.LICHT_PLAENE + plantext.CO2_PLAENE) == set(PLAENE_STANDARD)
    for plattform, keys in erwartet.items():
        for sprache in (DE, EN):
            assert set(sprache["entity"][plattform]) == keys, plattform
        assert set(ICONS["entity"][plattform]) == keys, plattform
    for sprache in (DE, EN):
        status = sprache["entity"]["sensor"]["status"]
        assert set(status["state"]) == {s.value for s in Status}
        assert set(status["state_attributes"]["grund"]["state"]) == {g.value for g in Grund}
        assert set(sprache["entity"]["sensor"]["nachfuellen_status"]["state"]) == {z.value for z in NfZustand}
        assert set(sprache["entity"]["select"]["heizstab_modus"]["state"]) == {m.value for m in Modus}
    assert set(ICONS["entity"]["sensor"]["status"]["state"]) == {s.value for s in Status}


def test_meldungstexte_vollstaendig() -> None:
    for sperre in NfSperre:
        assert f"nf_gesperrt_{sperre.value}" in texte.TEXTE["de"]
    for ende in NfEnde:
        assert f"nf_ende_{ende.value}" in texte.TEXTE["de"]
    rollen = set(re.findall(r'"rolle_([a-z_0-9]+)"', QUELLTEXT)) | set(re.findall(r'\(([a-z_]+), "([a-z_0-9]+)"\)', QUELLTEXT)[0:0])
    for rolle in ("temperatur", "temperatur_2", "raumtemperatur", "heizstab", "kuehlung", "beleuchtung", "filterpumpe", "co2", "licht_dimmbar", "ph", "pumpe_stufe", "pumpe_stoerung", "nf_pumpe", "nf_sensor", "nf_sensor_hoch", "leck", "werktag", "strompreis"):
        assert f"rolle_{rolle}" in texte.TEXTE["de"], rolle
    assert rollen <= {k.removeprefix("rolle_") for k in texte.TEXTE["de"] if k.startswith("rolle_")}
    for schluessel_ in re.findall(r'st\.t\(\s*"([a-z_0-9]+)"', QUELLTEXT):
        assert schluessel_ in texte.TEXTE["de"], schluessel_


def test_manifest_und_hacs() -> None:
    manifest = json.loads((ORDNER / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "pebs_aquarium"
    assert manifest["config_flow"] is True
    assert manifest["version"] == VERSION
    hacs = json.loads((WURZEL / "hacs.json").read_text(encoding="utf-8"))
    assert hacs["name"] == manifest["name"]
    assert (ORDNER / "brand" / "icon.png").exists() and (ORDNER / "brand" / "icon@2x.png").exists()
