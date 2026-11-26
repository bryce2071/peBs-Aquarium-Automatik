"""Baustein Licht und CO2: Lichtplanung mit Dimm-Rampen, CO2 nach Licht oder Zeitplan, pH."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import State

from .const import (
    CO2,
    CO2_MODUS_LICHT,
    CONF_CO2_MODUS,
    CONF_LICHT_DIMMBAR,
    CONF_LICHT_VERSATZ_AN,
    CONF_LICHT_VERSATZ_AUS,
    CONF_LICHT_ZEITQUELLE,
    CONF_PH_SENSOR,
    CONF_WERKTAG_SENSOR,
    E_CO2_FRUEHER_AUS,
    E_CO2_VORLAUF,
    E_LICHT_AUFGANG,
    E_LICHT_HELLIGKEIT,
    E_LICHT_UNTERGANG,
    E_PH_ALARM,
    E_PH_HYSTERESE,
    E_PH_ZIEL,
    LICHT,
    S_CO2_AUTOMATIK,
    S_LICHTAUTOMATIK,
    Z_CO2_AN_WERKTAG,
    Z_CO2_AN_WOCHENENDE,
    Z_CO2_AUS_WERKTAG,
    Z_CO2_AUS_WOCHENENDE,
    Z_CO2_PAUSE_BIS,
    Z_CO2_PAUSE_VON,
    Z_LICHT_AN_WERKTAG,
    Z_LICHT_AN_WOCHENENDE,
    Z_LICHT_AUS_WERKTAG,
    Z_LICHT_AUS_WOCHENENDE,
    Z_LICHT_PAUSE_BIS,
    Z_LICHT_PAUSE_VON,
    ZEITQUELLE_SONNE,
)
from .hilfen import zahl_text
from .steuerung import Baustein
from .zeitplan import (
    Zeitfenster,
    co2_nach_ph,
    fenster_aus_sonne,
    fenster_aus_uhrzeiten,
    helligkeit,
    ist_werktag,
    mit_pause,
    naechste_grenze,
)

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung

#: Helligkeit erst nachstellen, wenn sie sich um so viele Prozentpunkte geändert hat.
HELLIGKEIT_SCHRITT = 1.0


class LichtBaustein(Baustein):
    """Beleuchtung (Steckdose, dimmbare Lampen, Zeitplan) und CO2."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Einstellungen übernehmen."""
        super().__init__(st)
        o = st.optionen
        self.steckdose: str | None = o.get(LICHT) or None
        self.dimmbar: list[str] = list(o.get(CONF_LICHT_DIMMBAR) or [])
        self.sonne = o.get(CONF_LICHT_ZEITQUELLE) == ZEITQUELLE_SONNE
        self.versatz_an = timedelta(minutes=float(o.get(CONF_LICHT_VERSATZ_AN) or 0))
        self.versatz_aus = timedelta(minutes=float(o.get(CONF_LICHT_VERSATZ_AUS) or 0))
        self.werktag_sensor: str | None = o.get(CONF_WERKTAG_SENSOR) or None
        self.co2: str | None = o.get(CO2) or None
        self.co2_nach_licht = (o.get(CONF_CO2_MODUS) or CO2_MODUS_LICHT) == CO2_MODUS_LICHT
        self.ph_sensor: str | None = o.get(CONF_PH_SENSOR) or None

        self.licht_soll: float | None = None
        self._licht_befohlen: float | None = None
        self.licht_vor_leck: bool | None = None
        self.co2_soll: bool | None = None
        self.ph_alarm = False

    # ------------------------------------------------------------------ Baustein

    @property
    def licht_vorhanden(self) -> bool:
        """Steckdose oder dimmbare Lampen eingerichtet?"""
        return bool(self.steckdose or self.dimmbar)

    def entitaeten(self) -> dict[str, str]:
        """Steckdosen, Lampen, Werktag- und pH-Sensor."""
        ergebnis: dict[str, str] = {}
        if self.steckdose:
            ergebnis[self.steckdose] = LICHT
        for eid in self.dimmbar:
            ergebnis[eid] = "licht_dimmbar"
        if self.werktag_sensor:
            ergebnis[self.werktag_sensor] = "werktag"
        if self.co2:
            ergebnis[self.co2] = CO2
        if self.ph_sensor:
            ergebnis[self.ph_sensor] = "ph"
        return ergebnis

    def laden(self, daten: dict[str, Any]) -> None:
        """Lichtzustand vor einem Leckalarm."""
        wert = daten.get("licht_vor_leck")
        self.licht_vor_leck = wert if isinstance(wert, bool) else None

    def speichern(self) -> dict[str, Any]:
        """Lichtzustand vor einem Leckalarm."""
        return {"licht_vor_leck": self.licht_vor_leck}

    def starten(self, jetzt: datetime) -> None:
        """Nach dem Start einmal den Plan anwenden."""
        self._licht_befohlen = None
        self.pruefen(jetzt)

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """pH, Werktag oder Steckdosen geändert."""
        if entity_id in (self.ph_sensor, self.werktag_sensor, self.co2, self.steckdose) or entity_id in self.dimmbar:
            self.pruefen(jetzt)

    def takt(self, jetzt: datetime) -> None:
        """Rampen und Zeitplan."""
        self.pruefen(jetzt)

    # ------------------------------------------------------------------ Zeitfenster

    def _werktag(self, tag: date) -> bool:
        sensor = None
        if self.werktag_sensor and tag == self.st.heute():
            an = self.st.ist_an(self.werktag_sensor)
            sensor = an
        return ist_werktag(tag, sensor)

    def licht_fenster(self, tag: date) -> Zeitfenster:
        """Lichtzeiten eines Tages."""
        werktag = self._werktag(tag)
        st = self.st
        zone = st.lokal().tzinfo
        pause = (st.zeit(Z_LICHT_PAUSE_VON), st.zeit(Z_LICHT_PAUSE_BIS))
        if self.sonne:
            aufgang, untergang = self._sonnenzeiten(tag)
            fenster = fenster_aus_sonne(aufgang, untergang, werktag, self.versatz_an, self.versatz_aus)
            return mit_pause(fenster, tag, zone, pause)  # type: ignore[arg-type]
        return fenster_aus_uhrzeiten(
            tag, zone, werktag,  # type: ignore[arg-type]
            st.zeit(Z_LICHT_AN_WERKTAG), st.zeit(Z_LICHT_AUS_WERKTAG),
            st.zeit(Z_LICHT_AN_WOCHENENDE), st.zeit(Z_LICHT_AUS_WOCHENENDE),
            pause,
        )

    def co2_fenster(self, tag: date) -> Zeitfenster:
        """CO2-Zeiten eines Tages (vor dem Licht an, vor dem Licht aus – oder eigener Plan)."""
        st = self.st
        if self.co2_nach_licht:
            return self.licht_fenster(tag).verschoben(
                -timedelta(minutes=st.einstellungen[E_CO2_VORLAUF]),
                -timedelta(minutes=st.einstellungen[E_CO2_FRUEHER_AUS]),
            )
        return fenster_aus_uhrzeiten(
            tag, st.lokal().tzinfo, self._werktag(tag),  # type: ignore[arg-type]
            st.zeit(Z_CO2_AN_WERKTAG), st.zeit(Z_CO2_AUS_WERKTAG),
            st.zeit(Z_CO2_AN_WOCHENENDE), st.zeit(Z_CO2_AUS_WOCHENENDE),
            (st.zeit(Z_CO2_PAUSE_VON), st.zeit(Z_CO2_PAUSE_BIS)),
        )

    def _sonnenzeiten(self, tag: date) -> tuple[datetime | None, datetime | None]:
        try:
            from homeassistant.helpers.sun import get_astral_event_date  # noqa: PLC0415

            aufgang = get_astral_event_date(self.st.hass, "sunrise", tag)
            untergang = get_astral_event_date(self.st.hass, "sunset", tag)
        except Exception:  # noqa: BLE001 – ohne Standort keine Sonnenzeiten
            return None, None
        return (
            self.st.lokal(aufgang) if aufgang else None,
            self.st.lokal(untergang) if untergang else None,
        )

    # ------------------------------------------------------------------ Steuerung

    def pruefen(self, jetzt: datetime) -> None:
        """Licht und CO2 nach Plan schalten."""
        lokal = self.st.lokal(jetzt)
        if self.licht_vorhanden:
            self._licht(lokal)
        if self.co2:
            self._co2(lokal)
        self.st.aktualisieren("licht")

    def _licht(self, jetzt: datetime) -> None:
        st = self.st
        if st.leck_schaltet_aus(LICHT):
            if self.licht_vor_leck is None:
                self.licht_vor_leck = bool(st.ist_an(self.steckdose)) if self.steckdose else True
                st.speichern_spaeter()
            for eid in [self.steckdose, *self.dimmbar]:
                if eid:
                    st.schalten(eid, False)
            self._licht_befohlen = None
            return
        if self.licht_vor_leck is not None:
            if not st.schalter[S_LICHTAUTOMATIK] and self.steckdose and self.licht_vor_leck:
                st.schalten(self.steckdose, True)
            self.licht_vor_leck = None
            st.speichern_spaeter()
        if not st.schalter[S_LICHTAUTOMATIK]:
            self.licht_soll = None
            self._licht_befohlen = None
            return
        fenster = self.licht_fenster(jetzt.date())
        e = st.einstellungen
        soll = helligkeit(
            jetzt, fenster, e[E_LICHT_HELLIGKEIT],
            timedelta(minutes=e[E_LICHT_AUFGANG]), timedelta(minutes=e[E_LICHT_UNTERGANG]),
        )
        self.licht_soll = soll
        befohlen = self._licht_befohlen
        if befohlen is not None and abs(soll - befohlen) < HELLIGKEIT_SCHRITT and (soll > 0) == (befohlen > 0):
            return
        if self.dimmbar:
            for eid in self.dimmbar:
                st.licht_setzen(eid, soll, uebergang=55)
        elif self.steckdose:
            st.schalten(self.steckdose, soll > 0, erzwingen=befohlen is None or (soll > 0) != (befohlen > 0))
        if befohlen is None or (soll > 0) != (befohlen > 0):
            st.ereignis(
                st.t("licht_an", helligkeit=round(soll)) if soll > 0 else st.t("licht_aus"),
                logbuch=False,
            )
        self._licht_befohlen = soll

    def _co2(self, jetzt: datetime) -> None:
        st = self.st
        e = st.einstellungen
        ph = st.zahl(self.ph_sensor)
        if ph is not None and not 3.0 <= ph <= 11.0:
            ph = None
        if ph is not None and ph < e[E_PH_ALARM]:
            if not self.ph_alarm:
                self.ph_alarm = True
                st.ereignis(
                    st.t("ph_alarm", ph=zahl_text(ph, st.sprache, 2), grenze=zahl_text(e[E_PH_ALARM], st.sprache, 2)),
                    stufe=logging.WARNING, titel=st.t("ph_alarm_titel"), melden=True,
                )
        elif self.ph_alarm and ph is not None and ph >= e[E_PH_ALARM] + 0.1:
            self.ph_alarm = False
            st.ereignis(st.t("ph_alarm_ende", ph=zahl_text(ph, st.sprache, 2)), titel=st.t("ph_alarm_ende", ph=zahl_text(ph, st.sprache, 2)), melden=True)
        if not st.schalter[S_CO2_AUTOMATIK]:
            self.co2_soll = None
            if self.ph_alarm or st.leck_schaltet_aus(CO2):
                st.schalten(self.co2, False)
            return
        soll = self.co2_fenster(jetzt.date()).enthaelt(jetzt)
        if soll and ph is not None:
            nach_ph = co2_nach_ph(ph, e[E_PH_ZIEL], e[E_PH_HYSTERESE], st.ist_an(self.co2))
            soll = bool(nach_ph)
        if self.ph_alarm or st.leck_schaltet_aus(CO2):
            soll = False
        if soll != self.co2_soll and self.co2_soll is not None:
            st.ereignis(st.t("co2_an") if soll else st.t("co2_aus"), logbuch=False)
        self.co2_soll = soll
        st.schalten(self.co2, soll)

    # ------------------------------------------------------------------ Werte für Entitäten

    def plan_text(self, fenster: Zeitfenster) -> str | None:
        """„11:00–20:00“ bzw. mit Pause „11:00–13:00, 15:00–20:00“."""
        abschnitte = fenster.abschnitte()
        if not abschnitte:
            return None
        return ", ".join(
            f"{self.st.lokal(von):%H:%M}–{self.st.lokal(bis):%H:%M}" for von, bis in abschnitte
        )

    def licht_attribute(self) -> dict[str, Any]:
        """Plan von heute und morgen, nächste Schaltung, Soll-Helligkeit."""
        heute = self.st.heute()
        f_heute = self.licht_fenster(heute)
        f_morgen = self.licht_fenster(heute + timedelta(days=1))
        naechste = naechste_grenze(self.st.lokal(), [f_heute, f_morgen])
        return {
            "werktag": f_heute.werktag,
            "heute": self.plan_text(f_heute),
            "morgen": self.plan_text(f_morgen),
            "naechste_schaltung": naechste.isoformat() if naechste else None,
            "helligkeit_soll": self.licht_soll,
            "automatik": self.st.schalter[S_LICHTAUTOMATIK],
            "zeitquelle": "sonne" if self.sonne else "uhrzeit",
        }

    def co2_attribute(self) -> dict[str, Any]:
        """CO2-Plan und pH."""
        heute = self.st.heute()
        f_heute = self.co2_fenster(heute)
        f_morgen = self.co2_fenster(heute + timedelta(days=1))
        naechste = naechste_grenze(self.st.lokal(), [f_heute, f_morgen])
        return {
            "heute": self.plan_text(f_heute),
            "morgen": self.plan_text(f_morgen),
            "naechste_schaltung": naechste.isoformat() if naechste else None,
            "nach_licht": self.co2_nach_licht,
            "ph": self.st.zahl(self.ph_sensor),
            "automatik": self.st.schalter[S_CO2_AUTOMATIK],
        }

    async def async_licht_schalten(self, an: bool) -> None:
        """Licht von Hand (Steckdose und dimmbare Lampen)."""
        st = self.st
        if not self.licht_vorhanden:
            raise st.fehler("nicht_eingerichtet", geraet=st.t("rolle_beleuchtung"))
        for eid in [self.steckdose, *self.dimmbar]:
            if eid:
                st.schalten(eid, an, erzwingen=True)

    async def async_co2_schalten(self, an: bool) -> None:
        """CO2 von Hand."""
        st = self.st
        if not self.co2:
            raise st.fehler("nicht_eingerichtet", geraet=st.t("rolle_co2"))
        st.schalten(self.co2, an, erzwingen=True)

    @property
    def licht_an(self) -> bool | None:
        """Ist das Licht an (Steckdose oder irgendeine Lampe)?"""
        werte = [self.st.ist_an(eid) for eid in [self.steckdose, *self.dimmbar] if eid]
        if any(wert is True for wert in werte):
            return True
        if werte and all(wert is False for wert in werte):
            return False
        return None
