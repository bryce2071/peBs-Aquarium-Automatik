"""Baustein Nachfüllautomatik und Leckage."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import State, callback
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_LECK_AUSSCHALTEN,
    CONF_LECK_SENSOREN,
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
    NF_VORRAT_WARNUNG,
    S_NACHFUELLAUTOMATIK,
    SCHALT_WIEDERHOLUNG_NF,
    SENSOR_AN,
)
from .hilfen import zahl_text
from .nachfuellen import NfAktion, NfEingaenge, NfEinstellungen, NfSperre, NfZustand, Nachfuellautomatik
from .steuerung import Baustein

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung


class NachfuellBaustein(Baustein):
    """Wasser nachfüllen und Leckmelder überwachen."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Einstellungen übernehmen."""
        super().__init__(st)
        o = st.optionen
        self.pumpe: str | None = o.get(CONF_NF_PUMPE) or None
        self.sensor: str | None = o.get(CONF_NF_SENSOR) or None
        self.niedrig_bei_an = (o.get(CONF_NF_NIEDRIG_BEI) or SENSOR_AN) == SENSOR_AN
        self.sensor_hoch: str | None = o.get(CONF_NF_SENSOR_HOCH) or None
        self.hoch_bei_an = (o.get(CONF_NF_HOCH_BEI) or SENSOR_AN) == SENSOR_AN
        self.foerdermenge = float(o.get(CONF_NF_FOERDERMENGE) or 0)
        menge = float(o.get(CONF_NF_MENGE) or 0)
        max_laufzeit = timedelta(seconds=max(1.0, float(o.get(CONF_NF_MAX_LAUFZEIT) or 60)))
        if menge > 0 and self.foerdermenge > 0:
            max_laufzeit = min(max_laufzeit, timedelta(hours=menge / self.foerdermenge))
        self.max_laufzeit = max_laufzeit
        self.vorrat_gesamt = float(o.get(CONF_NF_VORRAT) or 0)
        self.automat = Nachfuellautomatik(
            NfEinstellungen(
                max_laufzeit=max_laufzeit,
                verzoegerung=timedelta(seconds=float(o.get(CONF_NF_VERZOEGERUNG) or 0)),
                nachlauf=timedelta(seconds=float(o.get(CONF_NF_NACHLAUF) or 0)),
                pause=timedelta(minutes=float(o.get(CONF_NF_PAUSE) or 0)),
                max_laeufe_tag=int(float(o.get(CONF_NF_MAX_LAEUFE) or 0)),
                max_liter_tag=float(o.get(CONF_NF_MAX_LITER) or 0),
                foerdermenge_l_h=self.foerdermenge,
            )
        )
        self.vorrat: float | None = self.vorrat_gesamt if self.vorrat_gesamt > 0 else None
        self.vorrat_gemeldet = False
        self.leck_sensoren: list[str] = list(o.get(CONF_LECK_SENSOREN) or [])
        self.leck_ausschalten: list[str] = list(o.get(CONF_LECK_AUSSCHALTEN) or [])
        self.leck_aktiv = False
        self.leck_nass: list[str] = []
        self.leck_seit: datetime | None = None
        self.trocken_gemeldet = False
        self._timer: Callable[[], None] | None = None

    @property
    def vorhanden(self) -> bool:
        """Nachfüllautomatik eingerichtet (Pumpe und Wasserstandssensor)?"""
        return bool(self.pumpe and self.sensor)

    @property
    def leck_vorhanden(self) -> bool:
        """Leckmelder eingerichtet?"""
        return bool(self.leck_sensoren)

    # ------------------------------------------------------------------ Baustein

    def entitaeten(self) -> dict[str, str]:
        """Pumpe, Sensoren, Leckmelder."""
        ergebnis: dict[str, str] = {}
        if self.vorhanden:
            ergebnis[self.pumpe] = "nf_pumpe"  # type: ignore[index]
            ergebnis[self.sensor] = "nf_sensor"  # type: ignore[index]
            if self.sensor_hoch:
                ergebnis[self.sensor_hoch] = "nf_sensor_hoch"
        for eid in self.leck_sensoren:
            ergebnis[eid] = "leck"
        return ergebnis

    def laden(self, daten: dict[str, Any]) -> None:
        """Zähler, Sperre, Vorrat und Leckalarm."""
        self.automat.laden(daten.get("automat"))
        vorrat = daten.get("vorrat")
        if self.vorrat_gesamt > 0 and isinstance(vorrat, (int, float)):
            self.vorrat = min(float(vorrat), self.vorrat_gesamt)
        self.vorrat_gemeldet = bool(daten.get("vorrat_gemeldet"))
        self.leck_aktiv = bool(daten.get("leck_aktiv")) and self.leck_vorhanden
        self.leck_seit = _zeitpunkt(daten.get("leck_seit"))

    def speichern(self) -> dict[str, Any]:
        """Zähler, Sperre, Vorrat und Leckalarm."""
        return {
            "automat": self.automat.als_dict(),
            "vorrat": self.vorrat,
            "vorrat_gemeldet": self.vorrat_gemeldet,
            "leck_aktiv": self.leck_aktiv,
            "leck_seit": self.leck_seit.isoformat() if self.leck_seit else None,
        }

    def starten(self, jetzt: datetime) -> None:
        """Sicherheit nach einem Neustart: Nachfüllpumpe aus."""
        if self.vorhanden and self.st.ist_an(self.pumpe):
            self.st.ereignis(
                self.st.t("nf_beendet", dauer=0, menge="", ergebnis=self.st.t("nf_ende_unterbrochen")),
                stufe=logging.WARNING,
            )
            self.st.schalten(self.pumpe, False, erzwingen=True)
        self.pruefen(jetzt)

    def stoppen(self) -> None:
        """Timer abmelden; eine laufende Nachfüllung wird beendet."""
        if self._timer:
            self._timer()
            self._timer = None
        if self.automat.laeuft and self.pumpe:
            self.st.schalten(self.pumpe, False, erzwingen=True)

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """Sensor, Pumpe oder Leckmelder geändert."""
        if entity_id in self.leck_sensoren or entity_id in (self.pumpe, self.sensor, self.sensor_hoch):
            self.pruefen(jetzt)

    def takt(self, jetzt: datetime) -> None:
        """Regelmäßig prüfen (Tageswechsel, Pause, Sicherheit)."""
        self.pruefen(jetzt)

    # ------------------------------------------------------------------ Sensoren

    def _melder(self, entity_id: str | None, bei_an: bool) -> bool | None:
        an = self.st.ist_an(entity_id)
        if an is None:
            return None
        return an if bei_an else not an

    @property
    def niedrig(self) -> bool | None:
        """Wasser fehlt laut Wasserstandssensor?"""
        return self._melder(self.sensor, self.niedrig_bei_an)

    @property
    def hoch(self) -> bool | None:
        """Überlaufschutz meldet „zu hoch“?"""
        return self._melder(self.sensor_hoch, self.hoch_bei_an) if self.sensor_hoch else None

    # ------------------------------------------------------------------ Prüfen

    @callback
    def pruefen(self, jetzt: datetime | None = None) -> None:
        """Leckage und Nachfüllung bewerten."""
        st = self.st
        jetzt = jetzt or st.utc()
        if not st.bereit:
            return
        self._leck_pruefen(jetzt)
        if self.vorhanden:
            self._nachfuellen(jetzt)
        st.aktualisieren("nachfuellen")

    def _nachfuellen(self, jetzt: datetime) -> None:
        st = self.st
        hoch_fehlt = self.sensor_hoch is not None and self.hoch is None
        eingaenge = NfEingaenge(
            freigabe=st.schalter[S_NACHFUELLAUTOMATIK],
            niedrig=self.niedrig,
            hoch=self.hoch,
            unterbrechen=st.wartung_aktiv or hoch_fehlt,
            leckage=self.leck_aktiv,
            pumpe_verfuegbar=st.verfuegbar(self.pumpe),
        )
        aktion = self.automat.pruefen(jetzt, st.lokal(jetzt).date(), eingaenge)
        self._umsetzen(aktion, jetzt)

    def _umsetzen(self, aktion: NfAktion, jetzt: datetime) -> None:
        st = self.st
        if aktion.pumpe is True:
            st.schalten(self.pumpe, True, wiederholung=SCHALT_WIEDERHOLUNG_NF)
        elif aktion.pumpe is False or (
            not self.automat.laeuft
            and st.ist_an(self.pumpe)
            and (st.schalter[S_NACHFUELLAUTOMATIK] or self.automat.sperre is not None)
        ):
            st.schalten(self.pumpe, False, wiederholung=SCHALT_WIEDERHOLUNG_NF)
        if aktion.gestartet:
            st.ereignis(st.t("nf_gestartet"), logbuch=True, schluessel="nachfuellen_status")
        if aktion.beendet is not None:
            liter = aktion.liter
            menge = st.t("nf_menge", liter=zahl_text(liter, st.sprache, 2)) if liter else ""
            st.ereignis(
                st.t(
                    "nf_beendet",
                    dauer=round(aktion.dauer_s or 0),
                    menge=menge,
                    ergebnis=st.t(f"nf_ende_{aktion.beendet.value}"),
                ),
                schluessel="nachfuellen_status",
            )
            if liter and self.vorrat is not None:
                self.vorrat = max(0.0, self.vorrat - liter)
                self._vorrat_pruefen()
            st.speichern_spaeter()
        if aktion.gesperrt is not None:
            self._gesperrt_melden(aktion.gesperrt)
            st.speichern_spaeter()
        self._timer_stellen(aktion.naechste_pruefung, jetzt)

    def _gesperrt_melden(self, sperre: NfSperre) -> None:
        st = self.st
        a = self.automat
        werte = {
            "sekunden": round(self.max_laufzeit.total_seconds()),
            "laeufe": a.laeufe_heute,
            "liter": zahl_text(a.liter_heute, st.sprache, 1),
        }
        st.ereignis(
            st.t(f"nf_gesperrt_{sperre.value}", **werte),
            stufe=logging.WARNING, titel=st.t("nf_gesperrt_titel"), melden=True,
            schluessel="nachfuellen_status",
        )

    def _vorrat_pruefen(self) -> None:
        if self.vorrat is None or self.vorrat_gesamt <= 0:
            return
        if self.vorrat <= self.vorrat_gesamt * NF_VORRAT_WARNUNG and not self.vorrat_gemeldet:
            self.vorrat_gemeldet = True
            st = self.st
            st.ereignis(
                st.t("nf_vorrat", liter=zahl_text(self.vorrat, st.sprache, 1)),
                stufe=logging.WARNING, titel=st.t("nf_vorrat_titel"), melden=True,
                schluessel="nachfuellen_status",
            )

    def _timer_stellen(self, zeitpunkt: datetime | None, jetzt: datetime) -> None:
        if self._timer:
            self._timer()
            self._timer = None
        if zeitpunkt is None:
            return
        verzoegerung = max(0.5, (zeitpunkt - jetzt).total_seconds() + 0.2)

        @callback
        def _faellig(_zeit: datetime) -> None:
            self._timer = None
            self.pruefen(self.st.utc())

        self._timer = async_call_later(self.st.hass, verzoegerung, _faellig)

    # ------------------------------------------------------------------ Leckage

    def _leck_pruefen(self, jetzt: datetime) -> None:
        if not self.leck_vorhanden:
            return
        st = self.st
        nass = [eid for eid in self.leck_sensoren if st.ist_an(eid)]
        self.leck_nass = nass
        if nass and not self.leck_aktiv:
            self.leck_aktiv = True
            self.leck_seit = jetzt
            self.trocken_gemeldet = False
            geraete = [st.t(f"rolle_{g}") for g in self.leck_ausschalten if self._eingerichtet(g)]
            aktionen = st.t("leck_aktionen", geraete=", ".join(geraete)) if geraete else ""
            if self.vorhanden:
                self.automat.sperren(NfSperre.LECKAGE)
                if self.pumpe:
                    st.schalten(self.pumpe, False, erzwingen=True)
                aktionen += st.t("leck_nf")
            st.ereignis(
                st.t("leck", sensoren=", ".join(st.name(eid) for eid in nass), aktionen=aktionen),
                stufe=logging.CRITICAL, titel=st.t("leck_titel"), melden=True, schluessel="leckage",
            )
            st.speichern_spaeter()
            st.temperatur.auswerten(jetzt)
            st.pumpe.pruefen(jetzt)
            st.licht.pruefen(jetzt)
        elif self.leck_aktiv and not nass and not self.trocken_gemeldet:
            self.trocken_gemeldet = True
            st.ereignis(
                st.t("leck_trocken"), stufe=logging.WARNING, titel=st.t("leck_trocken_titel"),
                melden=True, schluessel="leckage",
            )

    def _eingerichtet(self, geraet: str) -> bool:
        return bool(self.st.optionen.get(geraet)) or (
            geraet == "beleuchtung" and bool(self.st.licht.dimmbar)
        )

    async def async_leck_quittieren(self) -> None:
        """Leckalarm zurücksetzen – nur, wenn alle Melder trocken sind."""
        st = self.st
        nass = [eid for eid in self.leck_sensoren if st.ist_an(eid)]
        if nass:
            raise st.fehler("leck_noch_nass", sensoren=", ".join(st.name(eid) for eid in nass))
        self.leck_aktiv = False
        self.leck_seit = None
        self.trocken_gemeldet = False
        if self.automat.sperre is NfSperre.LECKAGE:
            self.automat.entsperren()
        st.ereignis(st.t("leck_quittiert"), schluessel="leckage")
        st.speichern_spaeter()
        st.neu_bewerten()

    # ------------------------------------------------------------------ Bedienung

    async def async_entsperren(self) -> None:
        """Sperre der Nachfüllautomatik aufheben."""
        st = self.st
        if self.leck_aktiv:
            raise st.fehler("leck_aktiv")
        self.automat.entsperren()
        st.ereignis(st.t("nf_entsperrt"), schluessel="nachfuellen_status")
        st.speichern_spaeter()
        self.pruefen(st.utc())

    async def async_jetzt_nachfuellen(self) -> None:
        """Sofort nachfüllen, falls der Sensor zu wenig Wasser meldet."""
        st = self.st
        if self.automat.sperre is not None:
            raise st.fehler("nf_gesperrt")
        self.automat.hand_starten()
        self.pruefen(st.utc())

    async def async_vorrat_aufgefuellt(self) -> None:
        """Vorratsbehälter wieder voll."""
        st = self.st
        if self.vorrat_gesamt <= 0:
            raise st.fehler("nicht_eingerichtet", geraet=st.t("rolle_nf_pumpe"))
        self.vorrat = self.vorrat_gesamt
        self.vorrat_gemeldet = False
        st.ereignis(st.t("nf_vorrat_aufgefuellt", liter=zahl_text(self.vorrat, st.sprache, 1)), schluessel="nachfuellen_status")
        st.speichern_spaeter()
        st.aktualisieren("nachfuellen")

    @property
    def zustand(self) -> NfZustand:
        """Zustand der Nachfüllautomatik."""
        return self.automat.zustand

    def attribute(self) -> dict[str, Any]:
        """Zusatzinfos."""
        a = self.automat
        return {
            "sperre": a.sperre.value if a.sperre else None,
            "wasser_fehlt": self.niedrig,
            "ueberlaufschutz": self.hoch,
            "max_laufzeit_s": round(self.max_laufzeit.total_seconds()),
            "laeufe_heute": a.laeufe_heute,
            "letzter_lauf": a.letzter_lauf,
        }


def _zeitpunkt(wert: Any) -> datetime | None:
    if not wert:
        return None
    try:
        return datetime.fromisoformat(str(wert))
    except ValueError:
        return None
