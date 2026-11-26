"""Baustein Filterpumpe und Filterpflege: Fütterungspause, Pumpe-aus-Warnung, Störungen, Reinigung."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import State

from .const import (
    CONF_ERINNERUNG_UHRZEIT,
    CONF_FILTER_MATTEN,
    CONF_FILTERART,
    CONF_PUMPE_STOERUNGEN,
    CONF_PUMPE_STUFE,
    CONF_PUMPE_WARNUNG_NACH,
    CONF_PUMPE_WIEDER_AN,
    CONF_VORWARNUNG_TAGE,
    CONF_WARTUNG_PUMPE_AUS,
    E_FILTER_INTERVALL,
    E_FILTER_INTERVALL_MONATE,
    E_FUTTERPAUSE_DAUER,
    FILTER_AUSSEN,
    FILTER_IN_MONATEN,
    MAX_FILTERMATTEN,
    OHNE_FUTTERPAUSE,
    PUMPE,
)
from .hilfen import zeit_aus_text
from .pflege import faelligkeit_text, naechste_matte, naechste_reinigung, tage_bis
from .steuerung import Baustein

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung


class PumpenBaustein(Baustein):
    """Filterpumpe überwachen und Filterreinigung erinnern."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Einstellungen übernehmen."""
        super().__init__(st)
        o = st.optionen
        self.pumpe: str | None = o.get(PUMPE) or None
        self.stufe: str | None = o.get(CONF_PUMPE_STUFE) or None
        self.stoerungen: list[str] = list(o.get(CONF_PUMPE_STOERUNGEN) or [])
        minuten = float(o.get(CONF_PUMPE_WARNUNG_NACH) or 0)
        self.warnung_nach = timedelta(minutes=minuten) if minuten > 0 else None
        self.wieder_an = bool(o.get(CONF_PUMPE_WIEDER_AN))
        self.pumpe_in_wartung_aus = bool(o.get(CONF_WARTUNG_PUMPE_AUS)) and self.pumpe is not None
        self.erinnerung = zeit_aus_text(o.get(CONF_ERINNERUNG_UHRZEIT), time(18, 0))
        self.vorwarnung_tage = int(float(o.get(CONF_VORWARNUNG_TAGE) or 0))
        self.filterart: str = o.get(CONF_FILTERART) or FILTER_AUSSEN
        #: Lange Standzeit (Filterbecken, Mattenfilter): Reinigungszyklus in Monaten
        self.in_monaten = self.filterart in FILTER_IN_MONATEN
        anzahl = max(1, min(MAX_FILTERMATTEN, int(float(o.get(CONF_FILTER_MATTEN) or 1))))
        #: Mehrere Filtermatten/-kammern werden reihum gereinigt: letztes Datum je Matte
        self.matten: dict[int, date | None] = {n: None for n in range(1, anzahl + 1)} if anzahl > 1 else {}

        self.futterpause_bis: datetime | None = None
        self.von_uns_aus = False
        self.aus_seit: datetime | None = None
        self.aus_gemeldet = False
        self.stoerung_aktiv: list[str] = []
        self._stoerung_gemeldet: set[str] = set()
        self.filter_zuletzt: date | None = None
        self.filter_gemeldet: dict[str, str] = {}

    # ------------------------------------------------------------------ Baustein

    def entitaeten(self) -> dict[str, str]:
        """Pumpe, Leistungsstufe und Störmelder."""
        ergebnis: dict[str, str] = {}
        if self.pumpe:
            ergebnis[self.pumpe] = PUMPE
        if self.stufe:
            ergebnis[self.stufe] = "pumpe_stufe"
        for eid in self.stoerungen:
            ergebnis[eid] = "pumpe_stoerung"
        return ergebnis

    def laden(self, daten: dict[str, Any]) -> None:
        """Fütterungspause, Merker und Filterdaten."""
        self.futterpause_bis = _zeitpunkt(daten.get("futterpause_bis")) if self.futterpause_moeglich else None
        self.von_uns_aus = bool(daten.get("von_uns_aus"))
        self.filter_zuletzt = _datum(daten.get("filter_zuletzt"))
        self.filter_gemeldet = dict(daten.get("filter_gemeldet") or {})
        gespeichert = daten.get("filter_matten") or {}
        for nummer in self.matten:
            self.matten[nummer] = _datum(gespeichert.get(str(nummer)))
        if self.matten and not any(self.matten.values()) and self.filter_zuletzt:
            # Von einer auf mehrere Matten umgestellt: die letzte Reinigung gilt für Matte 1.
            self.matten[1] = self.filter_zuletzt
        if self.matten:
            self.filter_zuletzt = max((d for d in self.matten.values() if d), default=None)

    def speichern(self) -> dict[str, Any]:
        """Fütterungspause, Merker und Filterdatum."""
        return {
            "futterpause_bis": self.futterpause_bis.isoformat() if self.futterpause_bis else None,
            "von_uns_aus": self.von_uns_aus,
            "filter_zuletzt": self.filter_zuletzt.isoformat() if self.filter_zuletzt else None,
            "filter_gemeldet": self.filter_gemeldet,
            "filter_matten": {str(n): d.isoformat() if d else None for n, d in self.matten.items()},
        }

    def starten(self, jetzt: datetime) -> None:
        """Nach dem Start prüfen (z. B. Fütterungspause während des Neustarts abgelaufen)."""
        self.pruefen(jetzt)

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """Pumpe oder Störmelder geändert."""
        if entity_id == self.pumpe or entity_id in self.stoerungen or entity_id == self.stufe:
            self.pruefen(jetzt)

    def takt(self, jetzt: datetime) -> None:
        """Pause, Warnung, Filtererinnerung."""
        self.pruefen(jetzt)
        self._filter_erinnern(jetzt)

    # ------------------------------------------------------------------ Pumpe

    @property
    def futterpause_moeglich(self) -> bool:
        """Fütterungspause nur mit Pumpe – und nicht beim Filterbecken (der Überlauf zöge das Futter ab)."""
        return self.pumpe is not None and self.filterart not in OHNE_FUTTERPAUSE

    @property
    def futterpause_aktiv(self) -> bool:
        """Fütterungspause läuft?"""
        return self.futterpause_bis is not None and self.st.utc() < self.futterpause_bis

    @property
    def soll_aus(self) -> bool:
        """Muss die Pumpe gerade aus sein (Pause, Wartung, Leckage)?"""
        return (
            self.futterpause_aktiv
            or (self.pumpe_in_wartung_aus and self.st.wartung_aktiv)
            or self.st.leck_schaltet_aus(PUMPE)
        )

    def pruefen(self, jetzt: datetime) -> None:
        """Pumpe steuern und überwachen."""
        if self.pumpe is None:
            return
        st = self.st
        if self.futterpause_bis is not None and jetzt >= self.futterpause_bis:
            self.futterpause_bis = None
            st.ereignis(st.t("futterpause_ende"))
            st.speichern_spaeter()
        an = st.ist_an(self.pumpe)
        if self.soll_aus:
            if an is not False:
                st.schalten(self.pumpe, False)
            if not self.von_uns_aus:
                self.von_uns_aus = True
                st.speichern_spaeter()
        elif self.von_uns_aus:
            if an:
                self.von_uns_aus = False
                st.ereignis(st.t("pumpe_wieder_an"))
                st.speichern_spaeter()
            else:
                st.schalten(self.pumpe, True)
        self._wachhund(jetzt, an)
        self._stoerungen_pruefen()
        st.aktualisieren("pumpe")

    def _wachhund(self, jetzt: datetime, an: bool | None) -> None:
        if an is False and not self.soll_aus and not self.von_uns_aus:
            if self.aus_seit is None:
                zustand = self.st.zustand(self.pumpe)
                self.aus_seit = min(zustand.last_changed, jetzt) if zustand else jetzt
                if self.st.bereit_seit and self.aus_seit < self.st.bereit_seit:
                    self.aus_seit = self.st.bereit_seit
            if (
                self.warnung_nach is not None
                and not self.aus_gemeldet
                and jetzt - self.aus_seit >= self.warnung_nach
            ):
                self.aus_gemeldet = True
                minuten = round((jetzt - self.aus_seit).total_seconds() / 60)
                if self.wieder_an:
                    self.st.schalten(self.pumpe, True)
                    nachricht = self.st.t("pumpe_aus_automatisch", minuten=minuten)
                else:
                    nachricht = self.st.t("pumpe_aus", minuten=minuten)
                self.st.ereignis(
                    nachricht, stufe=logging.WARNING, titel=self.st.t("pumpe_aus_titel"), melden=True
                )
            return
        if an:
            self.aus_seit = None
            self.aus_gemeldet = False

    def _stoerungen_pruefen(self) -> None:
        st = self.st
        aktiv = [eid for eid in self.stoerungen if st.ist_an(eid)]
        self.stoerung_aktiv = aktiv
        if aktiv and set(aktiv) - self._stoerung_gemeldet:
            self._stoerung_gemeldet = set(aktiv)
            st.ereignis(
                st.t("pumpe_stoerung", stoerungen=", ".join(st.name(eid) for eid in aktiv)),
                stufe=logging.WARNING, titel=st.t("pumpe_stoerung_titel"), melden=True,
            )
        elif not aktiv and self._stoerung_gemeldet:
            self._stoerung_gemeldet = set()
            st.ereignis(st.t("pumpe_stoerung_ende"), titel=st.t("pumpe_stoerung_ende"), melden=True)

    @property
    def stoerung(self) -> bool:
        """Störung: Störmelder aktiv, Pumpe unerwartet aus oder nicht erreichbar."""
        if self.pumpe is None:
            return False
        return bool(self.stoerung_aktiv) or self.aus_gemeldet or (
            self.st.bereit and not self.st.verfuegbar(self.pumpe)
        )

    def stoerung_attribute(self) -> dict[str, Any]:
        """Welche Störung."""
        return {
            "stoermelder": [self.st.name(eid) for eid in self.stoerung_aktiv],
            "aus_seit": self.aus_seit.isoformat() if self.aus_seit else None,
            "erreichbar": self.st.verfuegbar(self.pumpe),
        }

    async def async_futterpause(self, an: bool) -> None:
        """Fütterungspause starten oder beenden."""
        st = self.st
        if not self.futterpause_moeglich:
            raise st.fehler("nicht_eingerichtet", geraet=st.t("futterpause"))
        jetzt = st.utc()
        if an:
            self.futterpause_bis = jetzt + timedelta(minutes=st.einstellungen[E_FUTTERPAUSE_DAUER])
            st.ereignis(st.t("futterpause_start", uhrzeit=st.lokal(self.futterpause_bis).strftime("%H:%M")))
        elif self.futterpause_bis is not None:
            self.futterpause_bis = None
            st.ereignis(st.t("futterpause_ende"))
        st.speichern_spaeter()
        self.pruefen(jetzt)

    async def async_pumpe_schalten(self, an: bool) -> None:
        """Pumpe von Hand schalten (Einschalten beendet eine Fütterungspause)."""
        st = self.st
        if self.pumpe is None:
            raise st.fehler("nicht_eingerichtet", geraet=st.t("rolle_filterpumpe"))
        if an and self.futterpause_bis is not None:
            self.futterpause_bis = None
            st.ereignis(st.t("futterpause_ende"))
        st.schalten(self.pumpe, an, erzwingen=True)
        self.pruefen(st.utc())

    # ------------------------------------------------------------------ Filterreinigung

    @property
    def filter_naechste(self) -> date | None:
        """Nächste Filterreinigung."""
        e = self.st.einstellungen
        if self.in_monaten:
            return naechste_reinigung(self.filter_zuletzt, intervall_monate=e[E_FILTER_INTERVALL_MONATE])
        return naechste_reinigung(self.filter_zuletzt, e[E_FILTER_INTERVALL])

    @property
    def matte_naechste(self) -> int | None:
        """Welche Filtermatte als Nächstes dran ist (nur bei mehreren)."""
        return naechste_matte(self.matten) if self.matten else None

    def _matte_zusatz(self) -> str:
        matte = self.matte_naechste
        return self.st.t("filter_matte_dran", matte=matte) if matte is not None else ""

    def filter_in_tagen(self) -> int | None:
        """Tage bis zur nächsten Reinigung (negativ = überfällig)."""
        return tage_bis(self.filter_naechste, self.st.heute())

    def filter_text(self) -> str | None:
        """„in 2 Wochen und 3 Tagen“ usw. – bei mehreren Matten „Matte 3 in 4 Monaten“."""
        text = faelligkeit_text(self.filter_naechste, self.st.heute(), self.st.sprache)
        matte = self.matte_naechste
        if text and matte is not None:
            return self.st.t("filter_matte_text", matte=matte, wann=text)
        return text

    @property
    def filter_faellig(self) -> bool:
        """Reinigung heute fällig oder überfällig?"""
        tage = self.filter_in_tagen()
        return tage is not None and tage <= 0

    async def async_filter_gereinigt(self, tag: date | None = None, matte: int | None = None) -> None:
        """Reinigung erledigt (Taste) oder Datum eingetragen – bei mehreren Matten für die nächste (oder gewählte)."""
        st = self.st
        tag = tag or st.heute()
        nummer: int | None = None
        if self.matten:
            nummer = matte if matte in self.matten else self.matte_naechste
            assert nummer is not None
            self.matten[nummer] = tag
            self.filter_zuletzt = max(d for d in self.matten.values() if d)
        else:
            self.filter_zuletzt = tag
        self.filter_gemeldet = {}
        naechste = self.filter_naechste
        datum = naechste.strftime("%d.%m.%Y") if naechste else "–"
        if nummer is None:
            text = st.t("filter_gereinigt", datum=datum)
        else:
            text = st.t("filtermatte_gereinigt", matte=nummer, naechste=self.matte_naechste, datum=datum)
        st.ereignis(text, schluessel="filterreinigung")
        st.speichern_spaeter()
        st.aktualisieren("filter")

    def _filter_erinnern(self, jetzt: datetime) -> None:
        naechste = self.filter_naechste
        if naechste is None:
            return
        st = self.st
        lokal = st.lokal(jetzt)
        if lokal.time() < self.erinnerung:
            st.aktualisieren("filter")
            return
        heute = lokal.date()
        datum = naechste.strftime("%d.%m.%Y")
        if (
            self.vorwarnung_tage > 0
            and heute == naechste - timedelta(days=self.vorwarnung_tage)
            and self.filter_gemeldet.get("vorwarnung") != naechste.isoformat()
        ):
            self.filter_gemeldet["vorwarnung"] = naechste.isoformat()
            st.ereignis(
                st.t("filter_vorwarnung", wann=faelligkeit_text(naechste, heute, st.sprache), datum=datum)
                + self._matte_zusatz(),
                titel=st.t("filter_vorwarnung_titel"), melden=True, schluessel="filterreinigung",
            )
            st.speichern_spaeter()
        if heute >= naechste and self.filter_gemeldet.get("faellig") != heute.isoformat():
            self.filter_gemeldet["faellig"] = heute.isoformat()
            st.ereignis(
                st.t("filter_faellig", wann=faelligkeit_text(naechste, heute, st.sprache), datum=datum)
                + self._matte_zusatz(),
                titel=st.t("filter_faellig_titel"), melden=True, schluessel="filterreinigung",
            )
            st.speichern_spaeter()
        st.aktualisieren("filter")


def _datum(wert: Any) -> date | None:
    if not wert:
        return None
    try:
        return date.fromisoformat(str(wert))
    except ValueError:
        return None


def _zeitpunkt(wert: Any) -> datetime | None:
    if not wert:
        return None
    try:
        return datetime.fromisoformat(str(wert))
    except ValueError:
        return None
