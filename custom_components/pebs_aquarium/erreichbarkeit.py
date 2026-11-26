"""Erreichbarkeit der beteiligten Geräte ohne Home Assistant: Ausfälle zählen, Ursache benennen."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any


@dataclass
class Ausfaelle:
    """Ausfallstatistik einer Entität."""

    tag: str | None = None
    heute: int = 0
    heute_s: float = 0.0
    gesamt: int = 0
    gesamt_s: float = 0.0
    letzter_beginn: str | None = None
    letzte_dauer_s: float | None = None
    # laufender Ausfall (wird nicht gespeichert)
    seit: datetime | None = None
    gezaehlt: bool = False
    gemeldet: bool = False
    diagnose: str | None = None

    def tageswechsel(self, heute: str) -> None:
        """Tageszähler zurücksetzen."""
        if self.tag != heute:
            self.tag = heute
            self.heute = 0
            self.heute_s = 0.0

    def laufend_s(self, jetzt: datetime) -> float:
        """Dauer des laufenden, gezählten Ausfalls."""
        if self.seit is None or not self.gezaehlt:
            return 0.0
        return max(0.0, (jetzt - self.seit).total_seconds())

    def als_dict(self) -> dict[str, Any]:
        """Zum Speichern."""
        return {
            "tag": self.tag,
            "heute": self.heute,
            "heute_s": round(self.heute_s, 1),
            "gesamt": self.gesamt,
            "gesamt_s": round(self.gesamt_s, 1),
            "letzter_beginn": self.letzter_beginn,
            "letzte_dauer_s": None if self.letzte_dauer_s is None else round(self.letzte_dauer_s, 1),
        }

    @classmethod
    def aus_dict(cls, daten: Any) -> Ausfaelle:
        """Gespeicherte Statistik laden."""
        if not isinstance(daten, dict):
            return cls()
        return cls(
            tag=daten.get("tag"),
            heute=int(daten.get("heute") or 0),
            heute_s=float(daten.get("heute_s") or 0.0),
            gesamt=int(daten.get("gesamt") or 0),
            gesamt_s=float(daten.get("gesamt_s") or 0.0),
            letzter_beginn=daten.get("letzter_beginn"),
            letzte_dauer_s=daten.get("letzte_dauer_s"),
        )


@dataclass(slots=True)
class Pruefergebnis:
    """Was bei der Prüfung einer Entität passiert ist."""

    beginn: bool = False
    """Ausfall dauert jetzt lange genug, um zu zählen (Logeintrag mit Diagnose)."""
    melden: bool = False
    """Ausfall dauert so lange, dass benachrichtigt wird."""
    ende: bool = False
    """Gezählter Ausfall ist vorbei."""
    war_gemeldet: bool = False
    dauer_s: float | None = None


@dataclass
class Erreichbarkeitswaechter:
    """Überwacht die Erreichbarkeit mehrerer Entitäten."""

    zaehlen_ab: timedelta = timedelta(seconds=30)
    melden_nach: timedelta = timedelta(minutes=5)
    eintraege: dict[str, Ausfaelle] = field(default_factory=dict)

    def pruefen(
        self, entity_id: str, verfuegbar: bool, seit: datetime | None, jetzt: datetime, heute: str
    ) -> Pruefergebnis:
        """Zustand einer Entität verarbeiten."""
        eintrag = self.eintraege.setdefault(entity_id, Ausfaelle())
        eintrag.tageswechsel(heute)
        if verfuegbar:
            if eintrag.seit is None:
                return Pruefergebnis()
            ergebnis = Pruefergebnis()
            if eintrag.gezaehlt:
                sekunden = max(0.0, (jetzt - eintrag.seit).total_seconds())
                eintrag.letzte_dauer_s = sekunden
                eintrag.heute_s += sekunden
                eintrag.gesamt_s += sekunden
                ergebnis = Pruefergebnis(ende=True, war_gemeldet=eintrag.gemeldet, dauer_s=sekunden)
            eintrag.seit = None
            eintrag.gezaehlt = False
            eintrag.gemeldet = False
            eintrag.diagnose = None
            return ergebnis
        if eintrag.seit is None:
            eintrag.seit = min(seit, jetzt) if seit is not None else jetzt
        dauer = jetzt - eintrag.seit
        ergebnis = Pruefergebnis(dauer_s=dauer.total_seconds())
        if not eintrag.gezaehlt and dauer >= self.zaehlen_ab:
            eintrag.gezaehlt = True
            eintrag.heute += 1
            eintrag.gesamt += 1
            eintrag.letzter_beginn = eintrag.seit.isoformat()
            ergebnis.beginn = True
        if (
            eintrag.gezaehlt
            and not eintrag.gemeldet
            and self.melden_nach > timedelta(0)
            and dauer >= self.melden_nach
        ):
            eintrag.gemeldet = True
            ergebnis.melden = True
        return ergebnis

    def vergessen(self, behalten: set[str]) -> None:
        """Nicht mehr überwachte Entitäten entfernen."""
        for entity_id in [eid for eid in self.eintraege if eid not in behalten]:
            del self.eintraege[entity_id]

    def summe(self, jetzt: datetime, heute: str) -> dict[str, Any]:
        """Zusammenfassung über alle Entitäten (laufende Ausfälle eingerechnet)."""
        heute_anzahl = 0
        heute_s = 0.0
        gesamt = 0
        gesamt_s = 0.0
        letzter: tuple[str, str] | None = None
        for entity_id, eintrag in self.eintraege.items():
            eintrag.tageswechsel(heute)
            laufend = eintrag.laufend_s(jetzt)
            heute_anzahl += eintrag.heute
            heute_s += eintrag.heute_s + laufend
            gesamt += eintrag.gesamt
            gesamt_s += eintrag.gesamt_s + laufend
            if eintrag.letzter_beginn and (letzter is None or eintrag.letzter_beginn > letzter[1]):
                letzter = (entity_id, eintrag.letzter_beginn)
        return {
            "heute": heute_anzahl,
            "heute_s": heute_s,
            "gesamt": gesamt,
            "gesamt_s": gesamt_s,
            "letzter": letzter[0] if letzter else None,
        }

    def nicht_erreichbar(self) -> list[str]:
        """Entitäten mit laufendem, gezähltem Ausfall."""
        return [eid for eid, eintrag in self.eintraege.items() if eintrag.gezaehlt]


# ----------------------------------------------------------------------
# Diagnose


@dataclass
class DiagnoseDaten:
    """Gesammelte Hinweise zu einer nicht erreichbaren Entität."""

    deaktiviert: bool = False
    integration: str | None = None
    integration_zustand: str | None = None
    integration_grund: str | None = None
    geraet: str | None = None
    geraet_entitaeten: int = 0
    geraet_nicht_verfuegbar: int = 0
    integration_entitaeten: int = 0
    integration_nicht_verfuegbar: int = 0
    verbindung_aus: bool = False
    verbindung_fehler: str | None = None
    signal: str | None = None
    batterie: float | None = None
    ha_laeuft_seit_min: float | None = None
    vorlage: bool = False
    fehlt: bool = False


_DIAGNOSE = {
    "de": {
        "fehlt": "Entität existiert nicht (mehr) – in den Einstellungen der Integration neu auswählen.",
        "deaktiviert": "Entität ist deaktiviert.",
        "integration": "Integration „{integration}“ ist nicht geladen (Zustand: {zustand}{grund}).",
        "start": "Home Assistant läuft erst seit {minuten} min – die Integration ist evtl. noch nicht bereit.",
        "verbindung": "Gerät meldet keine Verbindung{fehler}.",
        "integration_weg": "Ganze Integration „{integration}“ betroffen ({aus} von {alle} Entitäten nicht verfügbar) – Cloud, Hub, Bridge oder Netzwerk prüfen.",
        "geraet_weg": "Gerät „{geraet}“ komplett offline (alle {alle} Entitäten) – Strom, WLAN/Bluetooth/Zigbee prüfen.",
        "geraet_teil": "Nur ein Teil von „{geraet}“ betroffen ({aus} von {alle}) – Gerät antwortet teilweise.",
        "batterie": "Batterie fast leer ({batterie} %).",
        "signal": "Letzte Signalstärke: {signal}.",
        "vorlage": "Vorlagen-Sensor – hängt von anderen Entitäten ab.",
        "unbekannt": "Keine Ursache erkennbar.",
        "grund": ", Grund: {grund}",
        "fehler": " ({fehler})",
    },
    "en": {
        "fehlt": "Entity does not exist (anymore) – select it again in the integration settings.",
        "deaktiviert": "Entity is disabled.",
        "integration": "Integration “{integration}” is not loaded (state: {zustand}{grund}).",
        "start": "Home Assistant has only been running for {minuten} min – the integration may not be ready yet.",
        "verbindung": "Device reports no connection{fehler}.",
        "integration_weg": "Whole integration “{integration}” affected ({aus} of {alle} entities unavailable) – check cloud, hub, bridge or network.",
        "geraet_weg": "Device “{geraet}” completely offline (all {alle} entities) – check power, Wi-Fi/Bluetooth/Zigbee.",
        "geraet_teil": "Only part of “{geraet}” affected ({aus} of {alle}) – device responds partially.",
        "batterie": "Battery almost empty ({batterie} %).",
        "signal": "Last signal strength: {signal}.",
        "vorlage": "Template sensor – depends on other entities.",
        "unbekannt": "No cause found.",
        "grund": ", reason: {grund}",
        "fehler": " ({fehler})",
    },
}


def diagnose_saetze(d: DiagnoseDaten, sprache: str = "de") -> list[str]:
    """Wahrscheinlichste Ursachen zuerst."""
    t = _DIAGNOSE["de" if sprache.startswith("de") else "en"]
    saetze: list[str] = []
    if d.fehlt:
        return [t["fehlt"]]
    if d.deaktiviert:
        saetze.append(t["deaktiviert"])
    if d.integration_zustand and d.integration_zustand != "loaded":
        grund = t["grund"].format(grund=d.integration_grund) if d.integration_grund else ""
        saetze.append(
            t["integration"].format(
                integration=d.integration or "?", zustand=d.integration_zustand, grund=grund
            )
        )
    if d.ha_laeuft_seit_min is not None and d.ha_laeuft_seit_min < 10:
        saetze.append(t["start"].format(minuten=max(1, round(d.ha_laeuft_seit_min))))
    if d.verbindung_aus:
        fehler = t["fehler"].format(fehler=d.verbindung_fehler) if d.verbindung_fehler else ""
        saetze.append(t["verbindung"].format(fehler=fehler))
    if (
        d.integration_entitaeten >= 3
        and d.integration_nicht_verfuegbar >= 0.8 * d.integration_entitaeten
        and d.integration_entitaeten > d.geraet_entitaeten
    ):
        saetze.append(
            t["integration_weg"].format(
                integration=d.integration or "?",
                aus=d.integration_nicht_verfuegbar,
                alle=d.integration_entitaeten,
            )
        )
    elif d.geraet_entitaeten > 1 and d.geraet_nicht_verfuegbar >= d.geraet_entitaeten:
        saetze.append(t["geraet_weg"].format(geraet=d.geraet or "?", alle=d.geraet_entitaeten))
    elif d.geraet_entitaeten > 1 and d.geraet_nicht_verfuegbar > 0:
        saetze.append(
            t["geraet_teil"].format(
                geraet=d.geraet or "?", aus=d.geraet_nicht_verfuegbar, alle=d.geraet_entitaeten
            )
        )
    if d.batterie is not None and d.batterie <= 15:
        saetze.append(t["batterie"].format(batterie=round(d.batterie)))
    if d.signal:
        saetze.append(t["signal"].format(signal=d.signal))
    if d.vorlage:
        saetze.append(t["vorlage"])
    return saetze or [t["unbekannt"]]


def dauer_text(sekunden: float | None, sprache: str = "de") -> str:
    """Dauer kurz: „45 s“, „12 min“, „2 h 5 min“, „3 d 4 h“."""
    if sekunden is None:
        return "–"
    s = int(round(sekunden))
    if s < 60:
        return f"{s} s"
    minuten = s // 60
    if minuten < 60:
        return f"{minuten} min"
    stunden, minuten = divmod(minuten, 60)
    if stunden < 24:
        return f"{stunden} h {minuten} min" if minuten else f"{stunden} h"
    tage, stunden = divmod(stunden, 24)
    return f"{tage} d {stunden} h" if stunden else f"{tage} d"
