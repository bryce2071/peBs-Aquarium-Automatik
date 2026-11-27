"""Version 1.5: eigene Helligkeit je Lampe, Schalter „Alle Lampen gleich hell“."""

from __future__ import annotations

from typing import Any

from conftest import GRUND_OPTIONEN, LAMPE, aquarium, einrichten, entitaet, laufen_lassen, ortszeit, warten
import ha_attrappe
import pytest
from test_version_1_4 import KANAL_1, KANAL_2, Sunriser, _steuerung

from custom_components.pebs_aquarium import b_licht
from custom_components.pebs_aquarium.sunriser import kanaele_text, kurven_text

LAMPE_2 = "light.aqua_lampe_2"


@pytest.fixture(autouse=True)
def _ohne_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(b_licht, "SUNRISER_PAUSE_S", 0)


def _helligkeit(hass: ha_attrappe.FakeHass, lampe: str) -> Any:
    befehle = [
        (srv, d.get("brightness_pct")) for dom, srv, d in hass.services.aufrufe
        if dom in ("light", "homeassistant") and d.get("entity_id") == lampe
    ]
    srv, prozent = befehle[-1]
    return 0 if srv == "turn_off" else prozent


async def _zwei_lampen() -> ha_attrappe.FakeHass:
    hass = aquarium()
    hass.states.setzen(LAMPE_2, "off", {"friendly_name": "Rückwand", "supported_features": 0})
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE, LAMPE_2]})
    return hass


def test_kanaele_und_kurven_zusammengefasst() -> None:
    assert kanaele_text([1, 2, 3, 4]) == "1–4"
    assert kanaele_text([1, 3, 4]) == "1, 3, 4"
    assert kanaele_text([8, 5, 6, 7, 2]) == "2, 5–8"
    kurve_85, kurve_80 = [(525, 0), (530, 85)], [(525, 0), (530, 80)]
    assert kurven_text({1: kurve_85, 2: kurve_85}) == "08:45 0 % · 08:50 85 %"
    assert kurven_text({1: kurve_85, 2: kurve_85, 3: kurve_85, 4: kurve_85, 5: kurve_80, 6: kurve_80}) == (
        "Kanal 1–4: 08:45 0 % · 08:50 85 % | Kanal 5, 6: 08:45 0 % · 08:50 80 %"
    )


async def test_eigene_helligkeit_je_lampe_und_alle_gleich() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))  # Plan 11–20 Uhr, Sonnenauf-/-untergang je 30 min
    hass = await _zwei_lampen()
    gleich = entitaet(hass, "switch.aquarium_licht_alle_gleich")
    lampe_2 = entitaet(hass, "number.aquarium_licht_helligkeit_aqua_lampe_2")
    assert gleich.is_on is True and gleich.entity_description.entity_category == "config"
    assert lampe_2._attr_translation_placeholders == {"lampe": "Rückwand"} and lampe_2.native_value == 100
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await warten(hass, minutes=12)
    assert _helligkeit(hass, LAMPE) == 100 and _helligkeit(hass, LAMPE_2) == 100

    # Eigene Helligkeit: die Rückwand nur halb so hell
    await lampe_2.async_set_native_value(50)
    await gleich.async_turn_off()
    await laufen_lassen()
    assert _helligkeit(hass, LAMPE) == 100 and _helligkeit(hass, LAMPE_2) == 50
    attribute = entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes
    assert attribute["alle_gleich"] is False and attribute["helligkeit_je_lampe"] == {LAMPE: 100, LAMPE_2: 50}

    # In der Abendrampe im selben Verhältnis
    ha_attrappe.UHR.stellen(ortszeit(26, 19, 45))
    await warten(hass, minutes=1)
    assert _helligkeit(hass, LAMPE) == 47 and _helligkeit(hass, LAMPE_2) == 23

    # Von Hand: die hellste Lampe mit „Helligkeit von Hand“, die anderen im Verhältnis
    ha_attrappe.UHR.stellen(ortszeit(26, 21))
    await warten(hass, minutes=1)
    await entitaet(hass, "number.aquarium_licht_hand_helligkeit").async_set_native_value(80)
    await entitaet(hass, "switch.aquarium_beleuchtung").async_turn_on()
    await warten(hass, minutes=11)
    assert _helligkeit(hass, LAMPE) == 80 and _helligkeit(hass, LAMPE_2) == 40

    # Wieder alle gleich: die eigene Helligkeit bleibt für später gespeichert
    await gleich.async_turn_on()
    await warten(hass, minutes=1)
    assert _helligkeit(hass, LAMPE_2) == 80 and lampe_2.native_value == 50
    await _steuerung(hass).async_stoppen()
    assert ha_attrappe.Store.daten["pebs_aquarium.eintrag1"]["LichtBaustein"]["lampen_helligkeit"] == {LAMPE_2: 50}


async def test_eine_lampe_ohne_eigene_regler() -> None:
    hass = aquarium()
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [LAMPE]})
    assert "switch.aquarium_licht_alle_gleich" not in hass.entitaeten
    assert not [eid for eid in hass.entitaeten if eid.startswith("number.aquarium_licht_helligkeit_")]


async def test_sunriser_kanaele_mit_eigener_helligkeit() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))
    hass = aquarium()
    sunriser = Sunriser(hass)
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [KANAL_1, KANAL_2], "licht_uebertragen": True})
    kanal_1 = entitaet(hass, "number.aquarium_licht_helligkeit_kanal_1")
    kanal_2 = entitaet(hass, "number.aquarium_licht_helligkeit_kanal_2")
    assert kanal_1._attr_translation_placeholders == {"lampe": "Kanal 1"}
    await entitaet(hass, "switch.aquarium_licht_alle_gleich").async_turn_off()
    await kanal_1.async_set_native_value(85)
    await kanal_2.async_set_native_value(80)
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    assert [m["percent"] for m in sunriser.tagesplaner[1]] == [0, 85, 85, 0]
    assert [m["percent"] for m in sunriser.tagesplaner[2]] == [0, 80, 80, 0]
    assert entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes["sunriser_kurve"] == (
        "Kanal 1: 11:00 0 % · 11:30 85 % · 19:30 85 % · 20:00 0 % | "
        "Kanal 2: 11:00 0 % · 11:30 80 % · 19:30 80 % · 20:00 0 %"
    )
    # Alle gleich: beide mit der gemeinsamen Helligkeit (100 %) – sofort neu übertragen
    await entitaet(hass, "switch.aquarium_licht_alle_gleich").async_turn_on()
    await laufen_lassen()
    assert sunriser.tagesplaner[1] == sunriser.tagesplaner[2] and sunriser.tagesplaner[1][1]["percent"] == 100
