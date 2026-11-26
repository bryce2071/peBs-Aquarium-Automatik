"""Baustein Temperatur: Messwerte prüfen, Heizstab und Kühlung regeln, Ausfall-Fallback."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import State

from .const import (
    BESTAETIGUNG,
    BESTAETIGUNG_TOLERANZ,
    CONF_ALARM_ABSTAND,
    CONF_AUSFALL_NACH,
    CONF_LITER,
    CONF_MAX_ABWEICHUNG,
    CONF_MAX_SPRUNG,
    CONF_PLAUSIBEL_MAX,
    CONF_PLAUSIBEL_MIN,
    CONF_RAUM_ABWEICHUNG,
    CONF_RAUMTEMPERATUR,
    CONF_SPERRZEIT,
    CONF_TEMPERATUR,
    CONF_TEMPERATUR_2,
    CONF_VERALTET_NACH,
    E_HYST_HEIZEN,
    E_HYST_KUEHLEN,
    E_MAX,
    E_MIN,
    E_WARTUNG_DAUER,
    HEIZ_MINDESTANTEIL,
    HEIZ_PRUEFDAUER,
    HEIZ_WIRKUNGSGRAD,
    HEIZSTAB,
    KUEHLUNG,
    TOTZONE,
    conf_watt,
)
from .hilfen import als_zahl, zahl_text
from .steuerung import Baustein
from .temperatur import (
    Abkuehlphase,
    Eingabe,
    Entscheidung,
    Grenzen,
    Heizphase,
    Kuehlphase,
    Lage,
    Messwert,
    Modus,
    Status,
    Temperaturfilter,
    Verwurf,
    aufheizdauer_min,
    entscheiden,
    grenzen_gueltig,
    kombinieren,
    lernen,
    stunden_bis_abgekuehlt,
    theoretische_rate,
)

#: Nach dem Heizen bzw. Kühlen zählt die Abkühlung erst nach dieser Zeit (Restwärme im Heizstab).
RUHE_NACH = timedelta(minutes=20)

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung

#: Verworfene Werte eines Sensors höchstens so oft protokollieren bzw. neu anfordern.
VERWURF_LOG_ABSTAND = timedelta(minutes=10)
UPDATE_ABSTAND = timedelta(minutes=2)
#: Rückkehr aus dem Temperaturalarm erst mit etwas Abstand zur Grenze.
ALARM_HYSTERESE = 0.2


class TemperaturBaustein(Baustein):
    """Wassertemperatur, Heizstab, Kühlung, Wartung."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Einstellungen übernehmen."""
        super().__init__(st)
        o = st.optionen
        self.sensor_1: str = o[CONF_TEMPERATUR]
        self.sensor_2: str | None = o.get(CONF_TEMPERATUR_2) or None
        self.raum: str | None = o.get(CONF_RAUMTEMPERATUR) or None
        self.heizstab: str | None = o.get(HEIZSTAB) or None
        self.kuehlung: str | None = o.get(KUEHLUNG) or None
        self.liter = float(o.get(CONF_LITER) or 0)
        self.heiz_watt = float(o.get(conf_watt(HEIZSTAB)) or 0)
        self.minimum = float(o[CONF_PLAUSIBEL_MIN])
        self.maximum = float(o[CONF_PLAUSIBEL_MAX])
        self.max_sprung = float(o[CONF_MAX_SPRUNG])
        self.ausfall_nach = timedelta(minutes=float(o[CONF_AUSFALL_NACH]))
        veraltet = float(o.get(CONF_VERALTET_NACH) or 0)
        self.veraltet_nach = timedelta(hours=veraltet) if veraltet > 0 else None
        self.max_abweichung = float(o[CONF_MAX_ABWEICHUNG])
        self.raum_abweichung = float(o[CONF_RAUM_ABWEICHUNG])
        self.sperrzeit = timedelta(minutes=float(o[CONF_SPERRZEIT]))
        self.alarm_abstand = float(o[CONF_ALARM_ABSTAND])

        self.filter_1 = self._neuer_filter()
        self.filter_2 = self._neuer_filter() if self.sensor_2 else None

        self.modus: dict[str, Modus] = {HEIZSTAB: Modus.AUTOMATIK, KUEHLUNG: Modus.AUTOMATIK}
        self.wartung_bis: datetime | None = None
        self.m1 = Messwert(None)
        self.m2: Messwert | None = None
        self.raum_wert: float | None = None
        self.lage = Lage(None, None, None, "keine")
        self.entscheidung: Entscheidung | None = None
        self.ohne_wert_seit: datetime | None = None
        self.ausfall = False
        self.ausfall_seit: datetime | None = None
        self.ausfall_grund: str | None = None
        self.heiz_aus_um: datetime | None = None
        self.kuehl_aus_um: datetime | None = None
        self.alarm: str | None = None
        self.uneinig_gemeldet = False
        self.heizphase = Heizphase()
        self.gelernte_rate: float | None = None
        self.abkuehlphase = Abkuehlphase()
        self.kuehlphase = Kuehlphase()
        #: Gelernte Abkühlrate ohne Heizen und Kühlen (K/h) und Kennwert k zur Raumtemperatur (1/h)
        self.abkuehlrate: float | None = None
        self.abkuehl_k: float | None = None
        self.abkuehl_messungen = 0
        #: Gelernte Kühlrate bei laufendem Lüfter (K/h)
        self.kuehlrate: float | None = None
        self.unwirksam_gemeldet = False
        self._quelle_vorher: str | None = None
        self._verwurf_log: dict[str, datetime] = {}
        self._update_angefordert: dict[str, datetime] = {}

    def _neuer_filter(self) -> Temperaturfilter:
        return Temperaturfilter(
            self.minimum, self.maximum, self.max_sprung, BESTAETIGUNG, BESTAETIGUNG_TOLERANZ
        )

    # ------------------------------------------------------------------ Baustein

    def entitaeten(self) -> dict[str, str]:
        """Sensoren und Steckdosen."""
        return {
            eid: rolle
            for eid, rolle in (
                (self.sensor_1, "temperatur"),
                (self.sensor_2, "temperatur_2"),
                (self.raum, "raumtemperatur"),
                (self.heizstab, HEIZSTAB),
                (self.kuehlung, KUEHLUNG),
            )
            if eid
        }

    def laden(self, daten: dict[str, Any]) -> None:
        """Betriebsarten, Wartung und Lernwert."""
        for geraet in (HEIZSTAB, KUEHLUNG):
            try:
                self.modus[geraet] = Modus((daten.get("modus") or {}).get(geraet, Modus.AUTOMATIK))
            except ValueError:
                self.modus[geraet] = Modus.AUTOMATIK
        self.wartung_bis = _zeitpunkt(daten.get("wartung_bis"))
        rate = als_zahl(daten.get("gelernte_rate"))
        self.gelernte_rate = rate if rate and rate > 0 else None
        for feld in ("abkuehlrate", "abkuehl_k", "kuehlrate"):
            wert = als_zahl(daten.get(feld))
            setattr(self, feld, wert if wert and wert > 0 else None)
        self.abkuehl_messungen = int(als_zahl(daten.get("abkuehl_messungen")) or 0)

    def speichern(self) -> dict[str, Any]:
        """Betriebsarten, Wartung und Lernwert."""
        return {
            "modus": {geraet: modus.value for geraet, modus in self.modus.items()},
            "wartung_bis": self.wartung_bis.isoformat() if self.wartung_bis else None,
            "gelernte_rate": self.gelernte_rate,
            "abkuehlrate": self.abkuehlrate,
            "abkuehl_k": self.abkuehl_k,
            "abkuehl_messungen": self.abkuehl_messungen,
            "kuehlrate": self.kuehlrate,
        }

    def starten(self, jetzt: datetime) -> None:
        """Erste Entscheidung, sobald Home Assistant läuft."""
        if self.st.ist_an(self.heizstab):
            self.heizphase.beginnen(jetzt, None)
        self.auswerten(jetzt)

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """Sensor oder Steckdose geändert."""
        if entity_id not in self.entitaeten():
            return
        alt_an = alt is not None and alt.state == "on"
        neu_an = neu is not None and neu.state == "on"
        if entity_id in (self.heizstab, self.kuehlung) and neu_an:
            self.abkuehlphase.beenden()
        if entity_id == self.kuehlung and alt_an != neu_an:
            if neu_an:
                self.kuehlphase.beginnen(jetzt, self.lage.kuehlen)
            else:
                rate = self.kuehlphase.beenden(jetzt, self.lage.kuehlen)
                if rate is not None:
                    self.kuehlrate = lernen(self.kuehlrate, rate)
                    self.st.speichern_spaeter()
        if entity_id == self.heizstab and alt_an != neu_an:
            if neu_an:
                self.heizphase.beginnen(jetzt, self.lage.heizen)
            else:
                self.heiz_aus_um = jetzt
                rate = self.heizphase.beenden(jetzt, self.lage.heizen)
                if rate is not None:
                    self.gelernte_rate = rate if self.gelernte_rate is None else round(
                        0.7 * self.gelernte_rate + 0.3 * rate, 3
                    )
                self.unwirksam_gemeldet = False
        if entity_id == self.kuehlung and alt_an and not neu_an:
            self.kuehl_aus_um = jetzt
        self.auswerten(jetzt)

    def takt(self, jetzt: datetime) -> None:
        """Zeitabhängiges: Bestätigung, Ausfallfrist, Wechselsperre, Wartungsende."""
        self.auswerten(jetzt)

    # ------------------------------------------------------------------ Einstellungen

    @property
    def grenzen(self) -> Grenzen:
        """Aktuelle Temperaturgrenzen."""
        e = self.st.einstellungen
        return Grenzen(e[E_MIN], e[E_MAX], e[E_HYST_HEIZEN], e[E_HYST_KUEHLEN])

    def einstellung_pruefen(self, schluessel: str, wert: float) -> None:
        """Grenzen müssen genug Abstand haben, sonst kämen sich Heizen und Kühlen in die Quere."""
        if schluessel not in (E_MIN, E_MAX, E_HYST_HEIZEN, E_HYST_KUEHLEN):
            return
        werte = {**self.st.einstellungen, schluessel: wert}
        neu = Grenzen(werte[E_MIN], werte[E_MAX], werte[E_HYST_HEIZEN], werte[E_HYST_KUEHLEN])
        if not grenzen_gueltig(neu, TOTZONE):
            noetig = neu.t_min + neu.hyst_heizen + TOTZONE + neu.hyst_kuehlen
            raise self.st.fehler(
                "abstand_zu_klein",
                minimum=zahl_text(neu.t_min, self.st.sprache),
                maximum=zahl_text(neu.t_max, self.st.sprache),
                noetig=zahl_text(noetig, self.st.sprache),
            )

    async def async_modus_setzen(self, geraet: str, modus: Modus) -> None:
        """Betriebsart setzen; „Ein“ für beide gleichzeitig gibt es nicht."""
        anderes = KUEHLUNG if geraet == HEIZSTAB else HEIZSTAB
        self.modus[geraet] = modus
        if modus is Modus.EIN and self.modus[anderes] is Modus.EIN:
            self.modus[anderes] = Modus.AUTOMATIK
            self.st.ereignis(
                self.st.t(
                    "modus_getauscht",
                    geraet=self.st.t(f"rolle_{geraet}"),
                    anderes=self.st.t(f"rolle_{anderes}"),
                )
            )
        self.st.speichern_spaeter()
        self.auswerten(self.st.utc())

    @property
    def wartung_aktiv(self) -> bool:
        """Wartung läuft?"""
        return self.wartung_bis is not None and self.st.utc() < self.wartung_bis

    async def async_wartung(self, an: bool) -> None:
        """Wartung (Wasserwechsel) starten oder beenden."""
        jetzt = self.st.utc()
        if an:
            self.wartung_bis = jetzt + timedelta(minutes=self.st.einstellungen[E_WARTUNG_DAUER])
            schluessel = "wartung_start_pumpe" if self.st.pumpe.pumpe_in_wartung_aus else "wartung_start"
            self.st.ereignis(
                self.st.t(schluessel, uhrzeit=self.st.lokal(self.wartung_bis).strftime("%H:%M"))
            )
        elif self.wartung_bis is not None:
            self.wartung_bis = None
            self.st.ereignis(self.st.t("wartung_ende"))
        self.st.speichern_spaeter()
        self.st.neu_bewerten()

    # ------------------------------------------------------------------ Auswertung

    def _messen(self, entity_id: str, filter_: Temperaturfilter, jetzt: datetime) -> Messwert:
        zustand = self.st.zustand(entity_id)
        roh = zustand.state if zustand is not None else None
        gemessen: datetime | None = None
        veraltet = False
        if zustand is not None:
            gemessen = getattr(zustand, "last_reported", None) or zustand.last_updated
            if self.veraltet_nach is not None and gemessen is not None:
                veraltet = jetzt - gemessen > self.veraltet_nach
        kandidat_vorher = filter_.kandidat
        messwert = filter_.pruefen(
            roh, gemessen, jetzt,
            raum=self.raum_wert, raum_abweichung=self.raum_abweichung, veraltet=veraltet,
        )
        if messwert.neu_verworfen:
            self._verwurf_melden(entity_id, messwert, jetzt)
        elif (
            kandidat_vorher is not None
            and filter_.kandidat is None
            and messwert.verwurf is None
            and messwert.wert is not None
            and abs(messwert.wert - kandidat_vorher) <= BESTAETIGUNG_TOLERANZ + 1e-9
        ):
            self.st.ereignis(self.st.t("sprung_bestaetigt", wert=zahl_text(messwert.wert, self.st.sprache)))
        return messwert

    def _verwurf_melden(self, entity_id: str, messwert: Messwert, jetzt: datetime) -> None:
        sprache = self.st.sprache
        grund = messwert.verwurf
        if grund is Verwurf.AUSSERHALB:
            text = self.st.t("verwurf_ausserhalb", min=zahl_text(self.minimum, sprache), max=zahl_text(self.maximum, sprache))
        elif grund is Verwurf.RAUM:
            text = self.st.t("verwurf_raum", abweichung=zahl_text(self.raum_abweichung, sprache))
        else:
            alt = messwert.wert
            text = self.st.t("verwurf_sprung", alt=zahl_text(alt, sprache))
        letzte = self._verwurf_log.get(entity_id)
        if letzte is None or jetzt - letzte >= VERWURF_LOG_ABSTAND:
            self._verwurf_log[entity_id] = jetzt
            self.st.ereignis(
                self.st.t("verworfen", wert=zahl_text(messwert.roh, sprache), sensor=self.st.name(entity_id), grund=text),
                stufe=logging.WARNING,
            )
        angefordert = self._update_angefordert.get(entity_id)
        if angefordert is None or jetzt - angefordert >= UPDATE_ABSTAND:
            self._update_angefordert[entity_id] = jetzt
            self.st.update_anfordern(entity_id)

    def _grund_text(self, messwert: Messwert) -> str:
        sprache = self.st.sprache
        match messwert.verwurf:
            case Verwurf.AUSSERHALB:
                return self.st.t("verwurf_ausserhalb", min=zahl_text(self.minimum, sprache), max=zahl_text(self.maximum, sprache))
            case Verwurf.RAUM:
                return self.st.t("verwurf_raum", abweichung=zahl_text(self.raum_abweichung, sprache))
            case Verwurf.VERALTET:
                stunden = self.veraltet_nach.total_seconds() / 3600 if self.veraltet_nach else 0
                return self.st.t("verwurf_veraltet", stunden=zahl_text(stunden, sprache, 0))
            case _:
                return self.st.t("verwurf_nicht_verfuegbar")

    def auswerten(self, jetzt: datetime) -> None:
        """Messwerte prüfen, entscheiden, schalten, melden."""
        st = self.st
        raum = st.zahl(self.raum)
        self.raum_wert = raum if raum is not None and -20 <= raum <= 60 else None
        self.m1 = self._messen(self.sensor_1, self.filter_1, jetzt)
        self.m2 = self._messen(self.sensor_2, self.filter_2, jetzt) if self.sensor_2 and self.filter_2 else None
        self.lage = kombinieren(self.m1, self.m2, self.max_abweichung)
        self._quelle_pruefen()
        self._ausfall_pruefen(jetzt)
        if self.wartung_bis is not None and jetzt >= self.wartung_bis:
            self.wartung_bis = None
            st.ereignis(st.t("wartung_ende"))
            st.speichern_spaeter()

        heiz_an = st.ist_an(self.heizstab)
        kuehl_an = st.ist_an(self.kuehlung)
        eingabe = Eingabe(
            lage=self.lage,
            grenzen=self.grenzen,
            ausfall=self.ausfall,
            halten=self.lage.anzeige is None and not self.ausfall,
            wartung=self.wartung_aktiv,
            leckage=st.leck_aktiv,
            heiz_vorhanden=self.heizstab is not None,
            kuehl_vorhanden=self.kuehlung is not None,
            heiz_modus=self.modus[HEIZSTAB],
            kuehl_modus=self.modus[KUEHLUNG],
            heiz_an=heiz_an,
            kuehl_an=kuehl_an,
            heiz_gesperrt=st.leck_schaltet_aus(HEIZSTAB),
            kuehl_gesperrt=st.leck_schaltet_aus(KUEHLUNG),
            heiz_wechselsperre=self._gesperrt(self.kuehl_aus_um, jetzt) or bool(kuehl_an),
            kuehl_wechselsperre=self._gesperrt(self.heiz_aus_um, jetzt) or bool(heiz_an),
            notfall_abstand=self.alarm_abstand,
        )
        self.entscheidung = entscheiden(eingabe)
        st.schalten_gruppe(
            [
                (self.heizstab, self.entscheidung.heizen) if self.entscheidung.heizen is not None else (None, False),
                (self.kuehlung, self.entscheidung.kuehlen) if self.entscheidung.kuehlen is not None else (None, False),
            ]
        )
        self._alarm_pruefen()
        self._heizung_pruefen(jetzt, heiz_an)
        self._abkuehlung_messen(jetzt, heiz_an, kuehl_an)
        st.aktualisieren("temperatur")

    def _abkuehlung_messen(self, jetzt: datetime, heiz_an: bool | None, kuehl_an: bool | None) -> None:
        """In Ruhephasen lernen, wie schnell das Wasser von selbst abkühlt."""
        ruhig = (
            not heiz_an and not kuehl_an and not self.ausfall and not self.wartung_aktiv
            and not any(aus is not None and jetzt - aus < RUHE_NACH for aus in (self.heiz_aus_um, self.kuehl_aus_um))
        )
        if not ruhig:
            self.abkuehlphase.beenden()
            return
        t = self.lage.anzeige
        if not self.abkuehlphase.aktiv:
            self.abkuehlphase.beginnen(jetzt, t, self.raum_wert)
            return
        messung = self.abkuehlphase.messen(jetzt, t, self.raum_wert)
        if messung is None:
            return
        rate, k = messung
        self.abkuehlrate = lernen(self.abkuehlrate, rate)
        if k is not None:
            self.abkuehl_k = lernen(self.abkuehl_k, k)
        self.abkuehl_messungen += 1
        self.st.speichern_spaeter()

    def minimum_erreicht_um(self) -> datetime | None:
        """Wann das Wasser von selbst die Mindesttemperatur erreicht (Heizstab springt an)."""
        if self.ausfall or self.st.ist_an(self.heizstab):
            return None
        stunden = stunden_bis_abgekuehlt(
            self.lage.heizen, self.grenzen.t_min, self.raum_wert, self.abkuehl_k, self.abkuehlrate
        )
        if stunden is None or stunden > 24 * 7:
            return None
        return self.st.utc() + timedelta(hours=stunden)

    def abkuehl_attribute(self) -> dict[str, Any]:
        """Kennwerte der Abkühlung."""
        return {
            "k_pro_stunde": self.abkuehl_k,
            "messungen": self.abkuehl_messungen,
            "raumtemperatur": self.raum_wert,
            "messung_laeuft": self.abkuehlphase.aktiv,
        }

    def _gesperrt(self, aus_um: datetime | None, jetzt: datetime) -> bool:
        return aus_um is not None and jetzt - aus_um < self.sperrzeit

    def _quelle_pruefen(self) -> None:
        st = self.st
        quelle = self.lage.quelle
        if self.sensor_2 and self._quelle_vorher in ("beide", "sensor_1") and quelle == "sensor_2":
            st.ereignis(st.t("sensor_ersatz", sensor=st.name(self.sensor_1), ersatz=st.name(self.sensor_2)), stufe=logging.WARNING)
        if self.sensor_2 and self._quelle_vorher in ("beide", "sensor_2") and quelle == "sensor_1":
            st.ereignis(st.t("sensor_ersatz", sensor=st.name(self.sensor_2), ersatz=st.name(self.sensor_1)), stufe=logging.WARNING)
        self._quelle_vorher = quelle
        if self.lage.uneinig and not self.uneinig_gemeldet:
            self.uneinig_gemeldet = True
            assert self.m2 is not None
            st.ereignis(
                st.t(
                    "uneinig",
                    abweichung=zahl_text(self.lage.abweichung, st.sprache),
                    wert1=zahl_text(self.m1.wert, st.sprache),
                    wert2=zahl_text(self.m2.wert, st.sprache),
                ),
                stufe=logging.WARNING, titel=st.t("uneinig_titel"), melden=True,
            )
        elif not self.lage.uneinig and self.uneinig_gemeldet and self.lage.quelle == "beide":
            self.uneinig_gemeldet = False
            st.ereignis(st.t("uneinig_ende"))

    def _ausfall_pruefen(self, jetzt: datetime) -> None:
        st = self.st
        if self.lage.anzeige is not None:
            self.ohne_wert_seit = None
            if self.ausfall:
                self.ausfall = False
                self.ausfall_seit = None
                self.ausfall_grund = None
                st.ereignis(
                    st.t("sensor_wieder", temperatur=zahl_text(self.lage.anzeige, st.sprache)),
                    titel=st.t("sensor_wieder_titel"), melden=True,
                )
            return
        if not st.bereit:
            return
        if self.ohne_wert_seit is None:
            self.ohne_wert_seit = jetzt
        if self.ausfall or jetzt - self.ohne_wert_seit < self.ausfall_nach:
            return
        self.ausfall = True
        self.ausfall_seit = self.ohne_wert_seit
        self.ausfall_grund = self._grund_text(self.m1)
        diagnose = st.erreichbarkeit.diagnose(self.sensor_1) if not st.verfuegbar(self.sensor_1) else None
        st.erreichbarkeit.ausfall_gemeldet(self.sensor_1)
        if self.sensor_2:
            st.erreichbarkeit.ausfall_gemeldet(self.sensor_2)
        st.ereignis(
            st.t(
                "sensor_ausfall",
                minuten=round((jetzt - self.ohne_wert_seit).total_seconds() / 60),
                grund=self.ausfall_grund,
                diagnose=f"\n{diagnose}" if diagnose else "",
            ),
            stufe=logging.WARNING, titel=st.t("sensor_ausfall_titel"), melden=True,
        )

    def _alarm_pruefen(self) -> None:
        st = self.st
        t = self.lage.anzeige
        if t is None:
            return
        g = self.grenzen
        sprache = st.sprache
        if self.alarm is None:
            if self.wartung_aktiv:
                return
            if t < g.t_min - self.alarm_abstand:
                self.alarm = "zu_kalt"
                st.ereignis(
                    st.t("alarm_kalt", temperatur=zahl_text(t, sprache), grenze=zahl_text(g.t_min, sprache)),
                    stufe=logging.WARNING, titel=st.t("alarm_kalt_titel"), melden=True,
                )
            elif t > g.t_max + self.alarm_abstand:
                self.alarm = "zu_warm"
                st.ereignis(
                    st.t("alarm_warm", temperatur=zahl_text(t, sprache), grenze=zahl_text(g.t_max, sprache)),
                    stufe=logging.WARNING, titel=st.t("alarm_warm_titel"), melden=True,
                )
            return
        zurueck = (
            t >= g.t_min - self.alarm_abstand + ALARM_HYSTERESE
            if self.alarm == "zu_kalt"
            else t <= g.t_max + self.alarm_abstand - ALARM_HYSTERESE
        )
        if zurueck:
            self.alarm = None
            st.ereignis(
                st.t("alarm_ende", temperatur=zahl_text(t, sprache)),
                titel=st.t("alarm_ende_titel"), melden=True,
            )

    def _heizung_pruefen(self, jetzt: datetime, heiz_an: bool | None) -> None:
        if not heiz_an:
            return
        if not self.heizphase.aktiv:
            self.heizphase.beginnen(jetzt, self.lage.heizen)
        self.heizphase.temperatur(self.lage.heizen)
        unwirksam = self.heizphase.pruefen(
            jetzt, self.lage.heizen, self.theoretische_rate, HEIZ_PRUEFDAUER, HEIZ_MINDESTANTEIL
        )
        if unwirksam and not self.unwirksam_gemeldet and not self.ausfall:
            self.unwirksam_gemeldet = True
            assert self.heizphase.start is not None and self.heizphase.t_start is not None
            anstieg = (self.lage.heizen or 0) - self.heizphase.t_start
            st = self.st
            st.ereignis(
                st.t(
                    "unwirksam",
                    minuten=round((jetzt - self.heizphase.start).total_seconds() / 60),
                    anstieg=zahl_text(anstieg, st.sprache),
                ),
                stufe=logging.WARNING, titel=st.t("unwirksam_titel"), melden=True,
            )

    # ------------------------------------------------------------------ Werte für Entitäten

    @property
    def status(self) -> Status:
        """Status der Regelung."""
        return self.entscheidung.status if self.entscheidung else Status.PRUEFUNG

    @property
    def theoretische_rate(self) -> float | None:
        """Erwärmung laut Liter und Watt (K/h, ohne Verluste)."""
        return theoretische_rate(self.heiz_watt, self.liter)

    @property
    def rate_fuer_prognose(self) -> float | None:
        """Gelernte Rate, sonst Theorie mit angenommenem Wirkungsgrad."""
        if self.gelernte_rate:
            return self.gelernte_rate
        theorie = self.theoretische_rate
        return theorie * HEIZ_WIRKUNGSGRAD if theorie else None

    @property
    def aufheizprognose(self) -> datetime | None:
        """Wann ist die Ausschalttemperatur voraussichtlich erreicht?"""
        if not self.st.ist_an(self.heizstab) or self.lage.heizen is None:
            return None
        g = self.grenzen
        minuten = aufheizdauer_min(self.lage.heizen, g.t_min + g.hyst_heizen, self.rate_fuer_prognose)
        if minuten is None:
            return None
        return self.st.utc() + timedelta(minutes=minuten)

    def status_attribute(self) -> dict[str, Any]:
        """Zusatzinfos zum Status."""
        e = self.entscheidung
        jetzt = self.st.utc()
        sperre_heizen = self.kuehl_aus_um + self.sperrzeit if self._gesperrt(self.kuehl_aus_um, jetzt) else None
        sperre_kuehlen = self.heiz_aus_um + self.sperrzeit if self._gesperrt(self.heiz_aus_um, jetzt) else None
        return {
            "grund": e.grund.value if e else None,
            "grund_heizstab": e.heiz_grund.value if e and e.heiz_grund else None,
            "grund_kuehlung": e.kuehl_grund.value if e and e.kuehl_grund else None,
            "quelle": self.lage.quelle,
            "sensor_1": self.m1.wert,
            "sensor_2": self.m2.wert if self.m2 else None,
            "raumtemperatur": self.raum_wert,
            "abweichung": self.lage.abweichung,
            "heizen_bis": round(self.grenzen.t_min + self.grenzen.hyst_heizen, 2),
            "kuehlen_bis": round(self.grenzen.t_max - self.grenzen.hyst_kuehlen, 2),
            "wechselsperre_heizen_bis": sperre_heizen.isoformat() if sperre_heizen else None,
            "wechselsperre_kuehlen_bis": sperre_kuehlen.isoformat() if sperre_kuehlen else None,
            "wartung_bis": self.wartung_bis.isoformat() if self.wartung_aktiv and self.wartung_bis else None,
            "zuletzt_verworfen": self.filter_1.verworfen,
            "zuletzt_verworfen_sensor_2": self.filter_2.verworfen if self.filter_2 else None,
        }


def _zeitpunkt(wert: Any) -> datetime | None:
    if not wert:
        return None
    try:
        return datetime.fromisoformat(str(wert))
    except ValueError:
        return None
