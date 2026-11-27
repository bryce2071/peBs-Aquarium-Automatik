"""Sensoren der Aquarium-Automatik."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory

from .const import GERAETE, PERIODEN, VERBRAUCHER
from .dauer import DAUER_PERIODEN
from .energie import periodenbeginn
from .entity import AquariumEntitaet
from .hilfen import runden
from .nachfuellen import NfZustand
from .steuerung import AquariumConfigEntry, AquariumSteuerung
from .temperatur import Status

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

PARALLEL_UPDATES = 0

Wert = Callable[[AquariumSteuerung], Any]


@dataclass(frozen=True, kw_only=True)
class AquariumSensorBeschreibung(SensorEntityDescription):
    """Woher ein Sensor Wert und Zusatzinfos nimmt."""

    wert: Wert
    attribute: Wert | None = None
    letzter_reset: Wert | None = None
    vorhanden: Callable[[AquariumSteuerung], bool] = lambda st: True
    gruppe: str = "temperatur"
    uebersetzung: str | None = None
    platzhalter: dict[str, str] | None = None


def _temperatur() -> list[AquariumSensorBeschreibung]:
    return [
        AquariumSensorBeschreibung(
            key="wassertemperatur",
            device_class=SensorDeviceClass.TEMPERATURE,
            native_unit_of_measurement="°C",
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=1,
            wert=lambda st: st.temperatur.lage.anzeige,
            attribute=lambda st: {
                "quelle": st.temperatur.lage.quelle,
                "sensor_1": st.temperatur.m1.wert,
                "sensor_2": st.temperatur.m2.wert if st.temperatur.m2 else None,
            },
        ),
        AquariumSensorBeschreibung(
            key="status",
            device_class=SensorDeviceClass.ENUM,
            options=[s.value for s in Status],
            wert=lambda st: st.temperatur.status.value,
            attribute=lambda st: st.temperatur.status_attribute(),
        ),
        AquariumSensorBeschreibung(
            key="aufheizprognose",
            device_class=SensorDeviceClass.TIMESTAMP,
            wert=lambda st: st.temperatur.aufheizprognose,
            vorhanden=lambda st: st.temperatur.heizstab is not None,
        ),
        AquariumSensorBeschreibung(
            key="aufheizrate",
            native_unit_of_measurement="K/h",
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=2,
            entity_category=EntityCategory.DIAGNOSTIC,
            wert=lambda st: runden(st.temperatur.gelernte_rate, 3),
            attribute=lambda st: {
                "theoretisch": runden(st.temperatur.theoretische_rate, 3),
                "fuer_prognose": runden(st.temperatur.rate_fuer_prognose, 3),
            },
            vorhanden=lambda st: st.temperatur.heizstab is not None,
        ),
        AquariumSensorBeschreibung(
            key="abkuehlrate",
            native_unit_of_measurement="K/h",
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=2,
            wert=lambda st: runden(st.temperatur.abkuehlrate, 3),
            attribute=lambda st: st.temperatur.abkuehl_attribute(),
        ),
        AquariumSensorBeschreibung(
            key="minimum_erreicht",
            device_class=SensorDeviceClass.TIMESTAMP,
            wert=lambda st: st.temperatur.minimum_erreicht_um(),
        ),
        AquariumSensorBeschreibung(
            key="kuehlrate",
            native_unit_of_measurement="K/h",
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=2,
            entity_category=EntityCategory.DIAGNOSTIC,
            wert=lambda st: runden(st.temperatur.kuehlrate, 3),
            vorhanden=lambda st: st.temperatur.kuehlung is not None,
        ),
    ]


def _energie_vorhanden(schluessel: str) -> Callable[[AquariumSteuerung], bool]:
    return lambda st: st.energie.zaehlwerk(schluessel) is not None


def _periode(schluessel: str, art: str, feld: str) -> Wert:
    def wert(st: AquariumSteuerung) -> float | None:
        zaehlwerk = st.energie.zaehlwerk(schluessel)
        if zaehlwerk is None:
            return None
        zaehlwerk.weiterschalten(st.lokal())
        return round(getattr(zaehlwerk.periode(art), feld), 4)

    return wert


def _vorperiode(schluessel: str, art: str, feld: str) -> Wert:
    def attribute(st: AquariumSteuerung) -> dict[str, Any]:
        zaehlwerk = st.energie.zaehlwerk(schluessel)
        if zaehlwerk is None:
            return {}
        periode = zaehlwerk.periode(art)
        vor = getattr(periode, f"vor_{feld}")
        return {"vorperiode": None if vor is None else round(vor, 4), "vorperiode_schluessel": periode.vor_schluessel}

    return attribute


def _energie() -> list[AquariumSensorBeschreibung]:
    liste: list[AquariumSensorBeschreibung] = [
        AquariumSensorBeschreibung(
            key="strompreis_aktuell",
            native_unit_of_measurement="EUR/kWh",
            suggested_display_precision=4,
            gruppe="energie",
            wert=lambda st: runden(st.energie.preis(), 5),
            attribute=lambda st: {"quelle": st.energie.preis_quelle()},
            vorhanden=lambda st: st.energie.vorhanden,
        )
    ]
    for v in VERBRAUCHER:
        liste.append(
            AquariumSensorBeschreibung(
                key=f"{v}_leistung",
                device_class=SensorDeviceClass.POWER,
                native_unit_of_measurement="W",
                state_class=SensorStateClass.MEASUREMENT,
                suggested_display_precision=1,
                gruppe="energie",
                wert=lambda st, v=v: st.energie.leistung(v),
                attribute=lambda st, v=v: {"erfassung": st.energie.art(v)},
                vorhanden=_energie_vorhanden(v),
            )
        )
        liste.append(
            AquariumSensorBeschreibung(
                key=f"{v}_energie",
                device_class=SensorDeviceClass.ENERGY,
                native_unit_of_measurement="kWh",
                state_class=SensorStateClass.TOTAL_INCREASING,
                suggested_display_precision=3,
                gruppe="energie",
                wert=lambda st, v=v: round(st.energie.zaehlwerk(v).kwh, 4),  # type: ignore[union-attr]
                vorhanden=_energie_vorhanden(v),
            )
        )
        liste.append(
            AquariumSensorBeschreibung(
                key=f"{v}_kosten",
                device_class=SensorDeviceClass.MONETARY,
                native_unit_of_measurement="EUR",
                state_class=SensorStateClass.TOTAL,
                suggested_display_precision=2,
                gruppe="energie",
                wert=lambda st, v=v: round(st.energie.zaehlwerk(v).eur, 4),  # type: ignore[union-attr]
                vorhanden=_energie_vorhanden(v),
            )
        )
        for art in PERIODEN:
            liste.append(
                AquariumSensorBeschreibung(
                    key=f"{v}_energie_{art}",
                    device_class=SensorDeviceClass.ENERGY,
                    native_unit_of_measurement="kWh",
                    state_class=SensorStateClass.TOTAL,
                    suggested_display_precision=3,
                    gruppe="energie",
                    wert=_periode(v, art, "kwh"),
                    attribute=_vorperiode(v, art, "kwh"),
                    letzter_reset=lambda st, art=art: periodenbeginn(art, st.lokal()),
                    vorhanden=_energie_vorhanden(v),
                )
            )
            liste.append(
                AquariumSensorBeschreibung(
                    key=f"{v}_kosten_{art}",
                    device_class=SensorDeviceClass.MONETARY,
                    native_unit_of_measurement="EUR",
                    state_class=SensorStateClass.TOTAL,
                    suggested_display_precision=2,
                    gruppe="energie",
                    wert=_periode(v, art, "eur"),
                    attribute=_vorperiode(v, art, "eur"),
                    letzter_reset=lambda st, art=art: periodenbeginn(art, st.lokal()),
                    vorhanden=_energie_vorhanden(v),
                )
            )
    for g in GERAETE:
        liste.append(
            AquariumSensorBeschreibung(
                key=f"{g}_laufzeit_tag",
                device_class=SensorDeviceClass.DURATION,
                native_unit_of_measurement="h",
                state_class=SensorStateClass.TOTAL_INCREASING,
                suggested_display_precision=2,
                gruppe="energie",
                wert=lambda st, g=g: _laufzeit(st, g),
                vorhanden=lambda st, g=g: g in st.energie.verbraucher and st.energie.verbraucher[g].steckdose is not None,
            )
        )
    return liste


def _laufzeit(st: AquariumSteuerung, geraet: str) -> float | None:
    v = st.energie.verbraucher.get(geraet)
    if v is None:
        return None
    v.zaehlwerk.weiterschalten(st.lokal())
    return round(v.zaehlwerk.laufzeit_s / 3600, 3)


def _filter() -> list[AquariumSensorBeschreibung]:
    return [
        AquariumSensorBeschreibung(
            key="filterreinigung",
            gruppe="filter",
            wert=lambda st: st.pumpe.filter_text(),
            attribute=lambda st: _filter_attribute(st),
        ),
        AquariumSensorBeschreibung(
            # Datum als Text im Format aus den Einstellungen (Home Assistant zeigt Datums-Sensoren sonst als 2026-11-27)
            key="filterreinigung_naechste",
            gruppe="filter",
            wert=lambda st: st.datum_text(st.pumpe.filter_naechste),
            attribute=lambda st: _datum_attribute(st, st.pumpe.filter_naechste),
        ),
        AquariumSensorBeschreibung(
            key="filterreinigung_in_tagen",
            native_unit_of_measurement="d",
            gruppe="filter",
            wert=lambda st: st.pumpe.filter_in_tagen(),
        ),
    ]


def _filter_attribute(st: AquariumSteuerung) -> dict[str, Any]:
    tage = st.pumpe.filter_in_tagen()
    naechste: date | None = st.pumpe.filter_naechste
    p = st.pumpe
    attribute: dict[str, Any] = {
        "filterart": p.filterart,
        "zuletzt": p.filter_zuletzt.isoformat() if p.filter_zuletzt else None,
        "naechste": naechste.isoformat() if naechste else None,
        "intervall_tage": None if p.in_monaten else round(st.einstellungen["filter_intervall"]),
        "intervall_monate": round(st.einstellungen["filter_intervall_monate"]) if p.in_monaten else None,
        "tage": tage,
        "wochen": None if tage is None else round(tage / 7, 1),
        "monate": None if tage is None else round(tage / 30.44, 1),
        **st.datums_attribute(),
    }
    if p.matten:
        attribute["naechste_matte"] = p.matte_naechste
        attribute["matten"] = [{"matte": n, "zuletzt": d.isoformat() if d else None} for n, d in p.matten.items()]
    return attribute


def _licht() -> list[AquariumSensorBeschreibung]:
    return [
        AquariumSensorBeschreibung(
            key="licht_plan",
            gruppe="licht",
            wert=lambda st: st.licht.plan_text(st.licht.licht_fenster(st.heute())),
            attribute=lambda st: st.licht.licht_attribute(),
            vorhanden=lambda st: st.licht.licht_vorhanden or (st.licht.co2 is not None and st.licht.co2_nach_licht),
        ),
        AquariumSensorBeschreibung(
            key="licht_dauer",
            device_class=SensorDeviceClass.DURATION,
            native_unit_of_measurement="h",
            suggested_display_precision=2,
            gruppe="licht",
            wert=lambda st: st.licht.lichtdauer_heute(),
            attribute=lambda st: st.licht.lichtdauer_attribute(),
            vorhanden=lambda st: st.licht.licht_vorhanden or (st.licht.co2 is not None and st.licht.co2_nach_licht),
        ),
        *(
            AquariumSensorBeschreibung(
                # Gemessene Beleuchtungsdauer (mindestens eine Lampe an) – heute, diese Woche, diesen Monat, dieses Jahr
                key=f"beleuchtungsdauer_{art}",
                device_class=SensorDeviceClass.DURATION,
                native_unit_of_measurement="h",
                state_class=SensorStateClass.TOTAL,
                suggested_display_precision=1,
                gruppe="licht",
                wert=lambda st, art=art: st.licht.lichtstunden(art),
                attribute=lambda st, art=art: st.licht.lichtstunden_attribute(art),
                letzter_reset=lambda st, art=art: periodenbeginn(art, st.lokal()),
                vorhanden=lambda st: st.licht.licht_vorhanden,
            )
            for art in DAUER_PERIODEN
        ),
        AquariumSensorBeschreibung(
            key="licht_helligkeit_soll",
            native_unit_of_measurement="%",
            gruppe="licht",
            wert=lambda st: st.licht.licht_soll,
            vorhanden=lambda st: st.licht.licht_vorhanden,
        ),
        AquariumSensorBeschreibung(
            key="co2_plan",
            gruppe="licht",
            wert=lambda st: st.licht.plan_text(st.licht.co2_fenster(st.heute())),
            attribute=lambda st: st.licht.co2_attribute(),
            vorhanden=lambda st: st.licht.co2 is not None,
        ),
    ]


def _nachfuellen() -> list[AquariumSensorBeschreibung]:
    da = lambda st: st.nachfuellen.vorhanden  # noqa: E731
    return [
        AquariumSensorBeschreibung(
            key="nachfuellen_status",
            device_class=SensorDeviceClass.ENUM,
            options=[z.value for z in NfZustand],
            gruppe="nachfuellen",
            wert=lambda st: st.nachfuellen.zustand.value,
            attribute=lambda st: st.nachfuellen.attribute(),
            vorhanden=da,
        ),
        AquariumSensorBeschreibung(
            key="nachfuellen_heute",
            device_class=SensorDeviceClass.WATER,
            native_unit_of_measurement="L",
            state_class=SensorStateClass.TOTAL_INCREASING,
            suggested_display_precision=2,
            gruppe="nachfuellen",
            wert=lambda st: round(st.nachfuellen.automat.liter_heute, 3) if st.nachfuellen.foerdermenge > 0 else None,
            vorhanden=da,
        ),
        AquariumSensorBeschreibung(
            key="nachfuellen_gesamt",
            device_class=SensorDeviceClass.WATER,
            native_unit_of_measurement="L",
            state_class=SensorStateClass.TOTAL_INCREASING,
            suggested_display_precision=1,
            gruppe="nachfuellen",
            wert=lambda st: round(st.nachfuellen.automat.liter_gesamt, 3) if st.nachfuellen.foerdermenge > 0 else None,
            vorhanden=da,
        ),
        AquariumSensorBeschreibung(
            key="nachfuellen_laeufe_heute",
            state_class=SensorStateClass.TOTAL_INCREASING,
            gruppe="nachfuellen",
            wert=lambda st: st.nachfuellen.automat.laeufe_heute,
            vorhanden=da,
        ),
        AquariumSensorBeschreibung(
            key="nachfuellen_letzte",
            device_class=SensorDeviceClass.TIMESTAMP,
            gruppe="nachfuellen",
            wert=lambda st: _iso((st.nachfuellen.automat.letzter_lauf or {}).get("ende")),
            attribute=lambda st: dict(st.nachfuellen.automat.letzter_lauf or {}),
            vorhanden=da,
        ),
        AquariumSensorBeschreibung(
            key="nachfuellen_vorrat",
            device_class=SensorDeviceClass.VOLUME_STORAGE,
            native_unit_of_measurement="L",
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=1,
            gruppe="nachfuellen",
            wert=lambda st: runden(st.nachfuellen.vorrat, 2),
            vorhanden=lambda st: st.nachfuellen.vorhanden and st.nachfuellen.vorrat_gesamt > 0,
        ),
    ]


def _duenger(st: AquariumSteuerung) -> list[AquariumSensorBeschreibung]:
    liste: list[AquariumSensorBeschreibung] = []
    for nummer, k in st.duenger.kanaele.items():
        name = {"name": k.name}
        kanal = lambda s, n=nummer: s.duenger.kanaele[n]  # noqa: E731
        liste += [
            AquariumSensorBeschreibung(
                key=f"duenger_{nummer}_rest",
                uebersetzung="duenger_rest",
                platzhalter=name,
                device_class=SensorDeviceClass.VOLUME_STORAGE,
                native_unit_of_measurement="mL",
                state_class=SensorStateClass.MEASUREMENT,
                suggested_display_precision=0,
                gruppe="duenger",
                wert=lambda s, kanal=kanal: runden(s.duenger.rest(kanal(s)), 1),
                vorhanden=lambda s, n=nummer: s.duenger.rest(s.duenger.kanaele[n]) is not None
                or s.duenger.kanaele[n].rest_eid is not None
                or s.duenger.kanaele[n].berechnet,
            ),
            AquariumSensorBeschreibung(
                key=f"duenger_{nummer}_fuellstand",
                uebersetzung="duenger_fuellstand",
                platzhalter=name,
                native_unit_of_measurement="%",
                state_class=SensorStateClass.MEASUREMENT,
                suggested_display_precision=0,
                gruppe="duenger",
                wert=lambda s, kanal=kanal: s.duenger.fuellstand(kanal(s)),
                vorhanden=lambda s, n=nummer: s.duenger.kanaele[n].behaelter_ml > 0,
            ),
            AquariumSensorBeschreibung(
                key=f"duenger_{nummer}_heute",
                uebersetzung="duenger_heute",
                platzhalter=name,
                device_class=SensorDeviceClass.VOLUME,
                native_unit_of_measurement="mL",
                state_class=SensorStateClass.TOTAL_INCREASING,
                suggested_display_precision=1,
                gruppe="duenger",
                wert=lambda s, kanal=kanal: s.duenger.heute(kanal(s)),
                vorhanden=lambda s, n=nummer: s.duenger.kanaele[n].menge_eid is not None,
            ),
            AquariumSensorBeschreibung(
                key=f"duenger_{nummer}_gesamt",
                uebersetzung="duenger_gesamt",
                platzhalter=name,
                device_class=SensorDeviceClass.VOLUME,
                native_unit_of_measurement="mL",
                state_class=SensorStateClass.TOTAL_INCREASING,
                suggested_display_precision=1,
                gruppe="duenger",
                wert=lambda s, kanal=kanal: round(kanal(s).gesamt_ml, 2),
                vorhanden=lambda s, n=nummer: s.duenger.kanaele[n].menge_eid is not None,
            ),
            AquariumSensorBeschreibung(
                key=f"duenger_{nummer}_letzte_dosierung",
                uebersetzung="duenger_letzte_dosierung",
                platzhalter=name,
                device_class=SensorDeviceClass.TIMESTAMP,
                gruppe="duenger",
                wert=lambda s, kanal=kanal: s.duenger.letzte_zeit(kanal(s)),
                attribute=lambda s, kanal=kanal: {"menge_ml": s.duenger.letzte_menge(kanal(s))},
                vorhanden=lambda s, n=nummer: s.duenger.kanaele[n].menge_eid is not None,
            ),
            AquariumSensorBeschreibung(
                key=f"duenger_{nummer}_reicht_noch",
                uebersetzung="duenger_reicht_noch",
                platzhalter=name,
                native_unit_of_measurement="d",
                suggested_display_precision=0,
                gruppe="duenger",
                wert=lambda s, kanal=kanal: s.duenger.reicht_noch(kanal(s)),
                vorhanden=lambda s, n=nummer: s.duenger.kanaele[n].menge_eid is not None,
            ),
        ]
    return liste


def _wasserwechsel() -> list[AquariumSensorBeschreibung]:
    return [
        AquariumSensorBeschreibung(
            key="wasserwechsel_letzter",
            gruppe="wasserwechsel",
            wert=lambda st: st.datum_text(st.wasserwechsel.letzter.datum if st.wasserwechsel.letzter else None),
            attribute=lambda st: {
                **st.wasserwechsel.attribute(),
                **_datum_attribute(st, st.wasserwechsel.letzter.datum if st.wasserwechsel.letzter else None),
            },
        ),
        AquariumSensorBeschreibung(
            key="wasserwechsel_tage_seit",
            native_unit_of_measurement="d",
            gruppe="wasserwechsel",
            wert=lambda st: st.wasserwechsel.tage_seit(),
        ),
        AquariumSensorBeschreibung(
            key="wasserwechsel_30_tage",
            native_unit_of_measurement="%",
            suggested_display_precision=0,
            gruppe="wasserwechsel",
            wert=lambda st: st.wasserwechsel.summe(30),
        ),
        AquariumSensorBeschreibung(
            key="wasserwechsel_naechster",
            gruppe="wasserwechsel",
            wert=lambda st: st.datum_text(st.wasserwechsel.naechster),
            attribute=lambda st: {"in_tagen": st.wasserwechsel.in_tagen(), **_datum_attribute(st, st.wasserwechsel.naechster)},
        ),
    ]


def _erreichbarkeit() -> list[AquariumSensorBeschreibung]:
    return [
        AquariumSensorBeschreibung(
            key="ausfaelle_heute",
            state_class=SensorStateClass.TOTAL_INCREASING,
            gruppe="erreichbarkeit",
            wert=lambda st: st.erreichbarkeit.summe()["heute"],
            attribute=lambda st: st.erreichbarkeit.geraete_attribute(),
        ),
        AquariumSensorBeschreibung(
            key="ausfaelle_gesamt",
            state_class=SensorStateClass.TOTAL_INCREASING,
            gruppe="erreichbarkeit",
            wert=lambda st: st.erreichbarkeit.summe()["gesamt"],
        ),
        AquariumSensorBeschreibung(
            key="ausfalldauer_heute",
            device_class=SensorDeviceClass.DURATION,
            native_unit_of_measurement="min",
            state_class=SensorStateClass.TOTAL_INCREASING,
            suggested_display_precision=0,
            gruppe="erreichbarkeit",
            wert=lambda st: round(st.erreichbarkeit.summe()["heute_s"] / 60, 1),
        ),
        AquariumSensorBeschreibung(
            key="ausfalldauer_gesamt",
            device_class=SensorDeviceClass.DURATION,
            native_unit_of_measurement="min",
            state_class=SensorStateClass.TOTAL_INCREASING,
            suggested_display_precision=0,
            gruppe="erreichbarkeit",
            wert=lambda st: round(st.erreichbarkeit.summe()["gesamt_s"] / 60, 1),
        ),
        AquariumSensorBeschreibung(
            key="letzter_ausfall",
            device_class=SensorDeviceClass.TIMESTAMP,
            gruppe="erreichbarkeit",
            wert=lambda st: st.erreichbarkeit.letzter_ausfall(),
            attribute=lambda st: st.erreichbarkeit.letzter_attribute(),
        ),
    ]


def beschreibungen(st: AquariumSteuerung) -> list[AquariumSensorBeschreibung]:
    """Alle Sensoren, die es bei diesen Einstellungen gibt."""
    alle = [
        *_temperatur(), *_energie(), *_filter(), *_licht(), *_nachfuellen(), *_duenger(st), *_wasserwechsel(),
        *_erreichbarkeit(),
    ]
    return [b for b in alle if b.vorhanden(st)]


def alle_schluessel() -> set[str]:
    """Übersetzungsschlüssel aller möglichen Sensoren (für Tests und Übersetzungen)."""
    schluessel = {
        b.uebersetzung or b.key
        for b in (*_temperatur(), *_energie(), *_filter(), *_licht(), *_nachfuellen(), *_wasserwechsel(), *_erreichbarkeit())
    }
    schluessel |= {
        "duenger_rest", "duenger_fuellstand", "duenger_heute", "duenger_gesamt",
        "duenger_letzte_dosierung", "duenger_reicht_noch",
    }
    return schluessel


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AquariumConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    st = entry.runtime_data
    async_add_entities([AquariumSensor(st, b) for b in beschreibungen(st)])


class AquariumSensor(AquariumEntitaet, SensorEntity):
    """Sensor nach Beschreibung."""

    entity_description: AquariumSensorBeschreibung

    def __init__(self, st: AquariumSteuerung, beschreibung: AquariumSensorBeschreibung) -> None:
        """Sensor anlegen."""
        super().__init__(
            st, "sensor", beschreibung.key,
            gruppe=beschreibung.gruppe,
            uebersetzung=beschreibung.uebersetzung,
            platzhalter=beschreibung.platzhalter,
        )
        self.entity_description = beschreibung

    @property
    def native_value(self) -> Any:
        """Aktueller Wert."""
        return self.entity_description.wert(self._st)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Zusatzinfos."""
        if self.entity_description.attribute is None:
            return None
        return self.entity_description.attribute(self._st)

    @property
    def last_reset(self) -> datetime | None:
        """Beginn der laufenden Periode."""
        if self.entity_description.letzter_reset is None:
            return None
        return self.entity_description.letzter_reset(self._st)


def _datum_attribute(st: AquariumSteuerung, tag: date | None) -> dict[str, Any]:
    """Datum maschinenlesbar (ISO) und die Formate aus den Einstellungen für Dashboard-Vorlagen."""
    return {"datum": tag.isoformat() if tag else None, **st.datums_attribute()}


def _iso(wert: Any) -> datetime | None:
    if not wert:
        return None
    try:
        return datetime.fromisoformat(str(wert))
    except ValueError:
        return None

