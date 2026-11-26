"""Baustein Erreichbarkeit: Ausfälle aller beteiligten Geräte zählen, Ursache suchen, melden."""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import State
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import AUSFALL_ZAEHLT_AB, CONF_ERREICHBAR_MELDEN
from .erreichbarkeit import Ausfaelle, DiagnoseDaten, Erreichbarkeitswaechter, dauer_text, diagnose_saetze
from .steuerung import NICHT_DA, Baustein

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung


class ErreichbarkeitsBaustein(Baustein):
    """Überwacht alle Entitäten, die die anderen Bausteine nutzen."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Meldefrist aus den Optionen."""
        super().__init__(st)
        minuten = float(st.optionen.get(CONF_ERREICHBAR_MELDEN) or 0)
        self.waechter = Erreichbarkeitswaechter(
            zaehlen_ab=AUSFALL_ZAEHLT_AB,
            melden_nach=timedelta(minutes=minuten) if minuten > 0 else timedelta(0),
        )
        self.rollen: dict[str, str] = {}
        self._schon_gemeldet: set[str] = set()
        self._sammel: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------ Baustein

    def laden(self, daten: dict[str, Any]) -> None:
        """Ausfallstatistik."""
        for entity_id, werte in (daten.get("eintraege") or {}).items():
            self.waechter.eintraege[entity_id] = Ausfaelle.aus_dict(werte)

    def speichern(self) -> dict[str, Any]:
        """Ausfallstatistik."""
        return {"eintraege": {eid: a.als_dict() for eid, a in self.waechter.eintraege.items()}}

    def starten(self, jetzt: datetime) -> None:
        """Überwachte Entitäten festlegen."""
        self.rollen = {
            eid: rolle
            for eid, rolle in self.st.beobachtete_entitaeten().items()
            if rolle != "strompreis"
        }
        self.waechter.vergessen(set(self.rollen))
        for eid in self.rollen:
            self._pruefen(eid, jetzt)
        self._ausgeben()
        self.st.aktualisieren("erreichbarkeit")

    def geaendert(self, entity_id: str, neu: State | None, alt: State | None, jetzt: datetime) -> None:
        """Zustand einer überwachten Entität geändert."""
        if self.st.bereit and entity_id in self.rollen:
            self._pruefen(entity_id, jetzt)
            self.st.aktualisieren("erreichbarkeit")

    def takt(self, jetzt: datetime) -> None:
        """Fristen (zählen ab 30 s, melden nach x min)."""
        if not self.st.bereit:
            return
        for eid in self.rollen:
            self._pruefen(eid, jetzt)
        self._ausgeben()
        self.st.aktualisieren("erreichbarkeit")

    # ------------------------------------------------------------------ Prüfen

    def rolle_text(self, entity_id: str) -> str:
        """„Heizstab“, „Stromzähler Heizstab“, „Dünger Eisen“ …"""
        st = self.st
        rolle = self.rollen.get(entity_id) or st.beobachtete_entitaeten().get(entity_id, "")
        if rolle.startswith("zaehler:"):
            return st.t("rolle_zaehler", geraet=st.t(f"rolle_{rolle.split(':', 1)[1]}"))
        if rolle.startswith("duenger:"):
            kanal = st.duenger.kanaele.get(int(rolle.split(":", 1)[1]))
            return st.t("rolle_duenger", name=kanal.name if kanal else "?")
        return st.t(f"rolle_{rolle}") if rolle else entity_id

    def anzeigename(self, entity_id: str) -> str:
        """Rolle und Name der Entität."""
        rolle = self.rolle_text(entity_id)
        name = self.st.name(entity_id)
        return rolle if name in (entity_id, rolle) else f"{rolle} ({name})"

    def _gruppe(self, entity_id: str) -> tuple[str, str]:
        """Meldungen je Gerät bündeln: Schlüssel und Name (Gerät oder Entität)."""
        hass = self.st.hass
        eintrag = er.async_get(hass).async_get(entity_id)
        if eintrag is not None and eintrag.device_id:
            geraet = dr.async_get(hass).async_get(eintrag.device_id)
            if geraet is not None:
                return eintrag.device_id, str(geraet.name_by_user or geraet.name or entity_id)
        return entity_id, self.anzeigename(entity_id)

    def _sammeln(self, art: str, entity_id: str, dauer_s: float | None = None, melden: bool = True) -> None:
        schluessel, name = self._gruppe(entity_id)
        gruppe = self._sammel.setdefault(
            schluessel, {"name": name, "beginn": [], "melden": [], "ende": [], "dauer": 0.0, "wieder_melden": False}
        )
        gruppe[art].append(entity_id)
        if dauer_s is not None:
            gruppe["dauer"] = max(gruppe["dauer"], dauer_s)
        if art == "ende" and melden:
            gruppe["wieder_melden"] = True

    def _pruefen(self, entity_id: str, jetzt: datetime) -> None:
        st = self.st
        zustand = st.zustand(entity_id)
        verfuegbar = zustand is not None and zustand.state not in NICHT_DA
        seit = zustand.last_changed if zustand is not None else None
        if seit is not None and st.bereit_seit is not None and seit < st.bereit_seit:
            seit = st.bereit_seit
        heute = st.lokal(jetzt).date().isoformat()
        ergebnis = self.waechter.pruefen(entity_id, verfuegbar, seit, jetzt, heute)
        if ergebnis.beginn:
            self.waechter.eintraege[entity_id].diagnose = self.diagnose(entity_id)
            self._sammeln("beginn", entity_id)
            st.speichern_spaeter()
        if ergebnis.melden:
            self.waechter.eintraege[entity_id].diagnose = self.diagnose(entity_id)
            if entity_id in self._schon_gemeldet:
                _LOGGER_DEBUG(entity_id)
            else:
                self._sammeln("melden", entity_id, ergebnis.dauer_s)
        if ergebnis.ende:
            self._sammeln(
                "ende", entity_id, ergebnis.dauer_s,
                melden=ergebnis.war_gemeldet and entity_id not in self._schon_gemeldet,
            )
            self._schon_gemeldet.discard(entity_id)
            st.speichern_spaeter()

    def _ausgeben(self) -> None:
        """Gesammelte Ereignisse ausgeben – je Gerät eine Meldung statt einer je Entität."""
        st = self.st
        for gruppe in self._sammel.values():
            name = gruppe["name"]
            dauer = dauer_text(gruppe["dauer"], st.sprache)
            if beginn := gruppe["beginn"]:
                diagnose = self.waechter.eintraege[beginn[0]].diagnose or ""
                if len(beginn) == 1:
                    text = st.t("ausfall_log", name=self.anzeigename(beginn[0]), entity_id=beginn[0], diagnose=diagnose)
                else:
                    text = st.t("ausfall_log_gruppe", geraet=name, liste=self._liste(beginn), diagnose=diagnose)
                st.ereignis(text, stufe=logging.WARNING, schluessel="letzter_ausfall")
            if melden := gruppe["melden"]:
                diagnose = self.waechter.eintraege[melden[0]].diagnose or ""
                if len(melden) == 1:
                    titel = st.t("erreichbar_titel", name=self.anzeigename(melden[0]))
                    text = st.t("erreichbar", dauer=dauer, diagnose=diagnose)
                else:
                    titel = st.t("erreichbar_titel", name=name)
                    text = st.t("erreichbar_gruppe", dauer=dauer, liste=self._liste(melden), diagnose=diagnose)
                st.melden(titel, text)
            if ende := gruppe["ende"]:
                if len(ende) == 1:
                    titel_name = self.anzeigename(ende[0])
                    text = st.t("wieder_log", name=titel_name, entity_id=ende[0], dauer=dauer)
                else:
                    titel_name = name
                    text = st.t("wieder_log_gruppe", geraet=name, liste=self._liste(ende), dauer=dauer)
                st.ereignis(text, schluessel="letzter_ausfall")
                if gruppe["wieder_melden"]:
                    st.melden(st.t("wieder_erreichbar_titel", name=titel_name), st.t("wieder_erreichbar", dauer=dauer))
        self._sammel.clear()

    def _liste(self, entity_ids: list[str]) -> str:
        return ", ".join(self.anzeigename(eid) for eid in entity_ids)

    def ausfall_gemeldet(self, entity_id: str | None) -> None:
        """Ein anderer Baustein hat diesen Ausfall schon gemeldet (keine Doppelmeldung)."""
        if entity_id:
            self._schon_gemeldet.add(entity_id)

    # ------------------------------------------------------------------ Diagnose

    def diagnose(self, entity_id: str | None) -> str:
        """Wahrscheinliche Ursache in einem Satz oder wenigen Sätzen."""
        if not entity_id:
            return ""
        try:
            daten = self._diagnose_daten(entity_id)
        except Exception:  # noqa: BLE001 – Diagnose darf nie die Steuerung stören
            logging.getLogger(__package__).debug("Diagnose für %s fehlgeschlagen", entity_id, exc_info=True)
            daten = DiagnoseDaten()
        return " ".join(diagnose_saetze(daten, self.st.sprache))

    def _diagnose_daten(self, entity_id: str) -> DiagnoseDaten:
        hass = self.st.hass
        d = DiagnoseDaten()
        ent_reg = er.async_get(hass)
        eintrag = ent_reg.async_get(entity_id)
        zustand = hass.states.get(entity_id)
        if eintrag is None and zustand is None:
            d.fehlt = True
            return d
        if self.st.bereit_seit is not None:
            d.ha_laeuft_seit_min = (self.st.utc() - self.st.bereit_seit).total_seconds() / 60
        if eintrag is None:
            return d
        d.deaktiviert = eintrag.disabled_by is not None
        d.vorlage = eintrag.platform == "template"
        if eintrag.config_entry_id:
            konfig = hass.config_entries.async_get_entry(eintrag.config_entry_id)
            if konfig is not None:
                d.integration = konfig.title or konfig.domain
                zustand_ce = getattr(konfig, "state", None)
                d.integration_zustand = getattr(zustand_ce, "value", None) if zustand_ce is not None else None
                d.integration_grund = getattr(konfig, "reason", None)
                alle = [
                    e for e in er.async_entries_for_config_entry(ent_reg, konfig.entry_id)
                    if e.disabled_by is None
                ]
                d.integration_entitaeten = len(alle)
                d.integration_nicht_verfuegbar = sum(1 for e in alle if self._nicht_da(e.entity_id))
        if eintrag.device_id:
            dev_reg = dr.async_get(hass)
            geraet = dev_reg.async_get(eintrag.device_id)
            if geraet is not None:
                d.geraet = geraet.name_by_user or geraet.name
            geschwister = [
                e for e in er.async_entries_for_device(ent_reg, eintrag.device_id)
                if e.disabled_by is None
            ]
            d.geraet_entitaeten = len(geschwister)
            d.geraet_nicht_verfuegbar = sum(1 for e in geschwister if self._nicht_da(e.entity_id))
            for e in geschwister:
                s = hass.states.get(e.entity_id)
                if s is None:
                    continue
                klasse = s.attributes.get("device_class") or e.device_class or e.original_device_class
                einheit = str(s.attributes.get("unit_of_measurement") or "")
                if e.entity_id.startswith("binary_sensor.") and klasse == "connectivity":
                    if s.state == "off":
                        d.verbindung_aus = True
                        fehler = s.attributes.get("last_error")
                        d.verbindung_fehler = str(fehler) if fehler else None
                elif klasse == "signal_strength" or einheit == "dBm":
                    if s.state not in NICHT_DA:
                        d.signal = f"{s.state} {einheit}".strip()
                elif klasse == "battery" and e.entity_id.startswith("sensor."):
                    with contextlib.suppress(ValueError):
                        d.batterie = float(s.state)
        return d

    def _nicht_da(self, entity_id: str) -> bool:
        zustand = self.st.hass.states.get(entity_id)
        return zustand is None or zustand.state in NICHT_DA

    # ------------------------------------------------------------------ Werte für Entitäten

    def summe(self) -> dict[str, Any]:
        """Ausfälle heute/gesamt, Dauer, letzter Ausfall."""
        jetzt = self.st.utc()
        return self.waechter.summe(jetzt, self.st.lokal(jetzt).date().isoformat())

    def letzter_ausfall(self) -> datetime | None:
        """Beginn des letzten gezählten Ausfalls."""
        letzter = self.summe()["letzter"]
        if not letzter:
            return None
        beginn = self.waechter.eintraege[letzter].letzter_beginn
        try:
            return datetime.fromisoformat(beginn) if beginn else None
        except ValueError:
            return None

    def letzter_attribute(self) -> dict[str, Any]:
        """Wer, wie lange, warum."""
        letzter = self.summe()["letzter"]
        if not letzter:
            return {}
        eintrag = self.waechter.eintraege[letzter]
        laufend = eintrag.gezaehlt
        dauer = eintrag.laufend_s(self.st.utc()) if laufend else eintrag.letzte_dauer_s
        return {
            "entitaet": letzter,
            "name": self.anzeigename(letzter),
            "dauer_min": None if dauer is None else round(dauer / 60, 1),
            "dauer": dauer_text(dauer, self.st.sprache),
            "laeuft_noch": laufend,
            "diagnose": eintrag.diagnose,
        }

    def geraete_attribute(self) -> dict[str, Any]:
        """Ausfälle je Gerät (für Tabellen im Dashboard)."""
        jetzt = self.st.utc()
        heute = self.st.lokal(jetzt).date().isoformat()
        geraete = []
        for eid in self.rollen:
            eintrag = self.waechter.eintraege.get(eid) or Ausfaelle()
            eintrag.tageswechsel(heute)
            laufend = eintrag.laufend_s(jetzt)
            geraete.append(
                {
                    "entitaet": eid,
                    "name": self.anzeigename(eid),
                    "erreichbar": not eintrag.gezaehlt,
                    "heute": eintrag.heute,
                    "heute_min": round((eintrag.heute_s + laufend) / 60, 1),
                    "gesamt": eintrag.gesamt,
                    "gesamt_min": round((eintrag.gesamt_s + laufend) / 60, 1),
                    "letzter_beginn": eintrag.letzter_beginn,
                    "letzte_dauer": dauer_text(laufend if eintrag.gezaehlt else eintrag.letzte_dauer_s, self.st.sprache),
                    "diagnose": eintrag.diagnose,
                }
            )
        return {"geraete": geraete}

    def nicht_erreichbar(self) -> list[str]:
        """Gerade nicht erreichbare Entitäten."""
        return [eid for eid in self.waechter.nicht_erreichbar() if eid in self.rollen]


def _LOGGER_DEBUG(entity_id: str) -> None:  # noqa: N802
    logging.getLogger(__package__).debug("Ausfall von %s wurde bereits gemeldet", entity_id)
