"""Version 1.4: Lichtplan in den Sunriser übertragen, Feintakt in der Ereignisschleife, Geräte-Registry ab HA 2026.11."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from conftest import GRUND_OPTIONEN, LECK, aquarium, einrichten, entitaet, laufen_lassen, ortszeit, setzen, warten
import ha_attrappe
import pytest

from custom_components.pebs_aquarium import b_licht
from custom_components.pebs_aquarium.sunriser import kurve_text, markierungen
from custom_components.pebs_aquarium.zeitplan import plan_lesen, tageskurve, tagesplan

Z = ha_attrappe.ZEITZONE
M = timedelta(minutes=1)

KANAL_1 = "light.sunriser_kanal_1"
KANAL_2 = "light.sunriser_kanal_2"
MANAGER_1 = "select.sunriser_kanal_1_manager"
MANAGER_2 = "select.sunriser_kanal_2_manager"


def _kurve(plan: str, tag: date, maximum: float = 80, auf: int = 5, ab: int = 5, zwischen: int = 1) -> list[tuple[int, int]]:
    return tageskurve(tagesplan(tag, Z, True, plan_lesen(plan)), tag, maximum, auf * M, ab * M, zwischen * M)


# ---------------------------------------------------------------- Kurve


def test_kurve_mit_mittagspause_wie_der_plan() -> None:
    tag = date(2026, 11, 27)
    assert _kurve("06:00–13:00, 15:00–23:00", tag) == [
        (360, 0), (365, 80), (779, 80), (780, 0), (900, 0), (901, 80), (1375, 80), (1380, 0),
    ]
    assert _kurve("08:45–23:00", tag, auf=60, ab=60) == [(525, 0), (585, 80), (1320, 80), (1380, 0)]


def test_kurve_grenzfaelle() -> None:
    tag = date(2026, 11, 27)
    assert _kurve("", tag) == [(0, 0)]  # ganzer Tag aus
    assert _kurve("10:00–12:00", tag, auf=0, ab=0) == [(600, 0), (601, 80), (719, 80), (720, 0)]  # mind. 1 min
    assert _kurve("10:00–10:10", tag, auf=30, ab=30) == [(600, 0), (605, 80), (610, 0)]  # Rampen gekürzt
    assert _kurve("20:00–24:00", tag, auf=30, ab=30) == [(1200, 0), (1230, 80), (1410, 80), (1440, 0)]
    assert _kurve("10:00–10:01", tag) == [(0, 0)]  # kürzer als zwei Minuten
    # Zeitumstellung (29.03.2026, 02:00 → 03:00): Minuten bleiben Uhrzeit
    assert _kurve("01:00–05:00", date(2026, 3, 29), auf=30, ab=30) == [(60, 0), (90, 80), (270, 80), (300, 0)]


def test_markierungen_fuer_den_tagesplaner() -> None:
    kurve = [(0, 0), (365, 80), (1440, 0)]
    assert markierungen(kurve) == [
        {"time": "00:00", "percent": 0}, {"time": "06:05", "percent": 80}, {"time": "24:00", "percent": 0},
    ]
    assert kurve_text(kurve) == "00:00 0 % · 06:05 80 % · 24:00 0 %"


# ---------------------------------------------------------------- Übertragung


class Sunriser:
    """Sunriser-Integration als Attrappe: Tagesplaner je Kanal, Betriebsart als Auswahl-Entität."""

    def __init__(self, hass: ha_attrappe.FakeHass) -> None:
        self.hass = hass
        self.eintrag = ha_attrappe.ConfigEntry(hass, {}, entry_id="SR1", title="Aqua Sunriser", domain="sunriser")
        hass.config_entries.liste.append(self.eintrag)
        self.tagesplaner: dict[int, list[dict[str, Any]]] = {1: [{"time": "12:00", "percent": 75}], 2: []}
        self.schreiben = 0
        for pwm, lampe, manager in ((1, KANAL_1, MANAGER_1), (2, KANAL_2, MANAGER_2)):
            hass.states.setzen(lampe, "off", {"friendly_name": f"Sunriser Kanal {pwm}", "supported_features": 0})
            hass.states.setzen(manager, "weekplanner", {"options": ["none", "dayplanner", "weekplanner", "fixed"]})
            hass.registry_eintraege[lampe] = ha_attrappe.RegistryEintrag(
                lampe, unique_id=f"SR1_pwm_{pwm}", platform="sunriser", config_entry_id="SR1", device_id="sunriser1",
            )
            hass.registry[("select", f"SR1_pwm_{pwm}_manager")] = manager
        hass.services.antworten[("sunriser", "get_dayplanner_schedule")] = self._lesen
        hass.services.antworten[("sunriser", "set_dayplanner_schedule")] = self._schreiben

    def _lesen(self, daten: dict[str, Any]) -> dict[str, Any]:
        return {"pwm": daten["pwm"], "markers": list(self.tagesplaner.get(daten["pwm"], []))}

    def _schreiben(self, daten: dict[str, Any]) -> None:
        assert "device_id" not in daten  # nur ein Sunriser: Gerät nicht nötig
        self.tagesplaner[daten["pwm"]] = daten["markers"]
        self.schreiben += 1

    def betriebsarten(self) -> list[str]:
        return [self.hass.states.get(MANAGER_1).state, self.hass.states.get(MANAGER_2).state]


@pytest.fixture(autouse=True)
def _ohne_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(b_licht, "SUNRISER_PAUSE_S", 0)


async def _sunriser_aquarium(**optionen: Any) -> tuple[ha_attrappe.FakeHass, Sunriser]:
    hass = aquarium()
    sunriser = Sunriser(hass)
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [KANAL_1, KANAL_2], "licht_uebertragen": True, **optionen})
    return hass, sunriser


def _steuerung(hass: ha_attrappe.FakeHass) -> Any:
    [eintrag] = hass.config_entries.async_entries("pebs_aquarium")
    return eintrag.runtime_data


def _lichtbefehle(hass: ha_attrappe.FakeHass) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (dom, srv, d) for dom, srv, d in hass.services.aufrufe
        if dom in ("light", "homeassistant") and d.get("entity_id") in (KANAL_1, KANAL_2)
    ]


WERKTAG = [{"time": "11:00", "percent": 0}, {"time": "11:30", "percent": 100},
           {"time": "19:30", "percent": 100}, {"time": "20:00", "percent": 0}]


async def test_sunriser_faehrt_den_plan_selbst() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))  # Donnerstag, mitten in der Lichtzeit (11–20 Uhr)
    hass, sunriser = await _sunriser_aquarium()
    # Ohne Lichtautomatik bleibt der Sunriser bei seinem Programm
    assert sunriser.schreiben == 0 and sunriser.betriebsarten() == ["weekplanner", "weekplanner"]

    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    assert sunriser.tagesplaner[1] == WERKTAG and sunriser.tagesplaner[2] == WERKTAG
    assert sunriser.betriebsarten() == ["dayplanner", "dayplanner"]
    assert _lichtbefehle(hass) == []  # keine Helligkeitsbefehle – der Sunriser dimmt selbst
    attribute = entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes
    assert attribute["sunriser_uebertragung"] is True and attribute["sunriser_fehler"] is None
    assert attribute["sunriser_kurve"] == "11:00 0 % · 11:30 100 % · 19:30 100 % · 20:00 0 %"
    assert entitaet(hass, "sensor.aquarium_licht_helligkeit_soll").native_value == 100

    # Nichts geändert: kein erneutes Schreiben, auch nicht nach dem regelmäßigen Abgleich
    await warten(hass, minutes=15)
    assert sunriser.schreiben == 2 and _lichtbefehle(hass) == []

    # Plan geändert: sofort neu übertragen
    await entitaet(hass, "text.aquarium_lichtplan_werktag").async_set_value("11:00–21:00")
    await laufen_lassen()
    assert sunriser.tagesplaner[1][-1] == {"time": "21:00", "percent": 0} and sunriser.schreiben == 4

    # Im Sunriser von Hand verstellt: beim nächsten Abgleich zurückgeschrieben
    sunriser.tagesplaner[2] = [{"time": "12:00", "percent": 50}]
    await warten(hass, minutes=11)
    assert sunriser.tagesplaner[2] == sunriser.tagesplaner[1]

    # Samstag: Wochenendplan (10–21 Uhr) direkt nach Mitternacht
    ha_attrappe.UHR.stellen(ortszeit(28, 0, 0, 30))
    hass.minute()
    await laufen_lassen()
    assert sunriser.tagesplaner[1][0] == {"time": "10:00", "percent": 0}

    # Lichtautomatik aus: der Sunriser fährt wieder sein eigenes Programm
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_off()
    await laufen_lassen()
    assert sunriser.betriebsarten() == ["weekplanner", "weekplanner"]
    assert entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes["sunriser_uebertragung"] is False


async def test_fruehere_betriebsart_bleibt_ueber_einen_neustart_gemerkt() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))
    hass, sunriser = await _sunriser_aquarium()
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    await _steuerung(hass).async_stoppen()
    gespeichert = ha_attrappe.Store.daten["pebs_aquarium.eintrag1"]["LichtBaustein"]["sunriser_vorher"]
    assert gespeichert == {MANAGER_1: "weekplanner", MANAGER_2: "weekplanner"}
    # Übertragung in den Einstellungen abgeschaltet: nach dem Neustart wird zurückgestellt
    neu = aquarium()
    sunriser_neu = Sunriser(neu)
    for manager in (MANAGER_1, MANAGER_2):
        neu.states.setzen(manager, "dayplanner")
    await einrichten(neu, {**GRUND_OPTIONEN, "licht_dimmbar": [KANAL_1, KANAL_2]})
    assert sunriser_neu.betriebsarten() == ["weekplanner", "weekplanner"]
    assert _steuerung(neu).licht.sunriser_vorher == {}


async def test_von_hand_wird_gehalten_und_endet_wieder_beim_sunriser() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))
    hass, sunriser = await _sunriser_aquarium()
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    await entitaet(hass, "switch.aquarium_beleuchtung").async_turn_off()  # von Hand aus
    await warten(hass, minutes=12)  # sanft herunter (Dimmzeit 10 min)
    vorher = len(_lichtbefehle(hass))
    assert vorher > 20
    await warten(hass, minutes=3)
    aus = [d for dom, srv, d in _lichtbefehle(hass)[vorher:] if srv == "turn_off" and d["entity_id"] == KANAL_1]
    assert len(aus) >= 5  # alle 30 s neu, sonst fährt der Sunriser nach einer Minute wieder seine Kurve
    assert sunriser.betriebsarten() == ["dayplanner", "dayplanner"]
    # Von Hand an endet an der nächsten Grenze (20 Uhr) – danach sendet die Integration nichts mehr
    ha_attrappe.UHR.stellen(ortszeit(26, 20, 0, 30))
    await warten(hass, minutes=15)
    anzahl = len(_lichtbefehle(hass))
    await warten(hass, minutes=5)
    assert len(_lichtbefehle(hass)) == anzahl


async def test_leckalarm_haelt_den_sunriser_aus() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))
    hass, sunriser = await _sunriser_aquarium(leck_sensoren=[LECK], leck_ausschalten=["beleuchtung"])
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    await setzen(hass, LECK, "on")
    await warten(hass, minutes=2)
    aus = [d for dom, srv, d in _lichtbefehle(hass) if srv == "turn_off" and d["entity_id"] == KANAL_2]
    assert len(aus) >= 3


async def test_fehler_beim_schreiben_wird_gemeldet_und_spaeter_nachgeholt() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))
    hass, sunriser = await _sunriser_aquarium()
    hass.services.fehler[("sunriser", "set_dayplanner_schedule", None)] = ha_attrappe.HomeAssistantError("Verbindung abgelehnt")
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    attribute = entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes
    assert attribute["sunriser_fehler"] == "Verbindung abgelehnt"
    assert sunriser.betriebsarten() == ["weekplanner", "weekplanner"]  # erst die Kurve, dann umstellen
    del hass.services.fehler[("sunriser", "set_dayplanner_schedule", None)]
    await warten(hass, minutes=2)
    assert sunriser.schreiben == 0  # nicht im Minutentakt erneut
    await warten(hass, minutes=4)
    assert sunriser.tagesplaner[1] == WERKTAG and sunriser.betriebsarten() == ["dayplanner", "dayplanner"]
    assert entitaet(hass, "sensor.aquarium_licht_plan").extra_state_attributes["sunriser_fehler"] is None


async def test_wartet_bis_die_sunriser_integration_geladen_ist() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))
    hass = aquarium()
    sunriser = Sunriser(hass)
    sunriser.eintrag.state = ha_attrappe.ConfigEntryState.SETUP_IN_PROGRESS  # Home Assistant startet noch
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [KANAL_1, KANAL_2], "licht_uebertragen": True})
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await warten(hass, minutes=2)
    assert not hass.services.gefiltert("sunriser") and _steuerung(hass).licht.sunriser_fehler is None
    sunriser.eintrag.state = ha_attrappe.ConfigEntryState.LOADED
    await warten(hass, minutes=1)  # beim nächsten Takt – nicht erst nach der Pause für Fehler
    assert sunriser.tagesplaner[1] == WERKTAG and sunriser.betriebsarten() == ["dayplanner", "dayplanner"]


async def test_ohne_sunriser_kanaele_bleibt_alles_wie_bisher() -> None:
    ha_attrappe.UHR.stellen(ortszeit(26, 14))
    hass = aquarium()
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": ["light.aqua_sunriser"], "licht_uebertragen": True})
    licht = _steuerung(hass).licht
    assert licht.kanaele == [] and licht.sunriser_attribute() == {}
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await warten(hass, minutes=12)
    assert hass.services.gefiltert("light", "turn_on")
    assert not hass.services.gefiltert("sunriser")


async def test_mit_mehreren_sunrisern_wird_das_geraet_genannt() -> None:
    hass = aquarium()
    Sunriser(hass)
    hass.config_entries.liste.append(ha_attrappe.ConfigEntry(hass, {}, entry_id="SR2", domain="sunriser"))
    from custom_components.pebs_aquarium.sunriser import kanaele  # noqa: PLC0415

    gefunden = kanaele(hass, [KANAL_1, KANAL_2, "light.andere_lampe"])
    assert [(k.pwm, k.geraet, k.manager) for k in gefunden] == [(1, "sunriser1", MANAGER_1), (2, "sunriser1", MANAGER_2)]
    assert gefunden[0].dienstdaten() == {"pwm": 1, "device_id": "sunriser1"}


# ---------------------------------------------------------------- Ereignisschleife und Geräte


async def test_feintakt_und_takt_laufen_als_callback() -> None:
    """Ohne @callback führt Home Assistant Zeitgeber in einem Hilfsthread aus (Fehler in 1.3.0)."""
    ha_attrappe.UHR.stellen(ortszeit(26, 11, 5))  # in der Morgenrampe
    hass = aquarium()
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": ["light.aqua_sunriser"]})
    await entitaet(hass, "switch.aquarium_lichtautomatik").async_turn_on()
    await laufen_lassen()
    assert hass.timer and all(getattr(t.rueckruf, "_hass_callback", False) for t in hass.timer)
    assert all(getattr(r, "_hass_callback", False) for r in hass.intervalle)


async def test_untergeraete_verweisen_ueber_die_geraete_id() -> None:
    hass = aquarium()
    await einrichten(hass, {**GRUND_OPTIONEN, "licht_dimmbar": [KANAL_1]})
    registry = ha_attrappe.DeviceRegistry(hass)
    haupt = registry.async_get_device_by_identifier(("pebs_aquarium", "eintrag1"), "eintrag1")
    unter = registry.async_get_device_by_identifier(("pebs_aquarium", "eintrag1_beleuchtung"), "eintrag1")
    assert haupt is not None and unter is not None and unter.via_device_id == haupt.id
