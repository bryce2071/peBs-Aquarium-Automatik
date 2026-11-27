"""Baustein Wasserwechsel: Liste mit Datum und Prozent, Formular zum Eintragen, Ändern und Löschen."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from .const import CONF_LITER, E_WW_INTERVALL, E_WW_PROZENT
from .hilfen import zahl_text
from .pflege import faelligkeit_text, tage_bis
from .steuerung import Baustein

if TYPE_CHECKING:
    from .steuerung import AquariumSteuerung

#: So viele Einträge stehen in den Attributen (die Liste selbst ist unbegrenzt).
MAX_IN_ATTRIBUTEN = 100


def prozent_text(prozent: float, sprache: str) -> str:
    """„35“ bzw. „35,5“."""
    return str(int(prozent)) if float(prozent).is_integer() else zahl_text(prozent, sprache, 1)


@dataclass(slots=True)
class Wasserwechsel:
    """Ein Wasserwechsel."""

    nummer: int
    datum: date
    prozent: float


class WasserwechselBaustein(Baustein):
    """Wasserwechsel protokollieren; das Formular besteht aus Auswahl, Datum, Prozent und zwei Tasten."""

    def __init__(self, st: AquariumSteuerung) -> None:
        """Leere Liste."""
        super().__init__(st)
        self.liter = float(st.optionen.get(CONF_LITER) or 0)
        self.eintraege: list[Wasserwechsel] = []
        self.naechste_nummer = 1
        #: Im Formular gewählter Eintrag (None = neuer Eintrag)
        self.auswahl: int | None = None
        #: Datum im Formular (None = heute)
        self.form_datum: date | None = None
        self.gemeldet: str | None = None

    # ------------------------------------------------------------------ Baustein

    def laden(self, daten: dict[str, Any]) -> None:
        """Liste und Merker."""
        self.eintraege = []
        for wert in daten.get("eintraege") or []:
            try:
                self.eintraege.append(
                    Wasserwechsel(int(wert["nummer"]), date.fromisoformat(wert["datum"]), float(wert["prozent"]))
                )
            except (KeyError, TypeError, ValueError):
                continue
        self.naechste_nummer = max(
            [int(daten.get("naechste_nummer") or 1), *(e.nummer + 1 for e in self.eintraege)]
        )
        self.gemeldet = daten.get("gemeldet")

    def speichern(self) -> dict[str, Any]:
        """Liste und Merker."""
        return {
            "eintraege": [
                {"nummer": e.nummer, "datum": e.datum.isoformat(), "prozent": e.prozent} for e in self.eintraege
            ],
            "naechste_nummer": self.naechste_nummer,
            "gemeldet": self.gemeldet,
        }

    def takt(self, jetzt: datetime) -> None:
        """Erinnerung, wenn ein Intervall eingestellt ist."""
        naechster = self.naechster
        if naechster is None:
            return
        st = self.st
        lokal = st.lokal(jetzt)
        if lokal.time() < st.pumpe.erinnerung:
            return
        heute = lokal.date()
        if heute >= naechster and self.gemeldet != heute.isoformat():
            self.gemeldet = heute.isoformat()
            st.ereignis(
                st.t("ww_faellig", wann=faelligkeit_text(naechster, heute, st.sprache)),
                titel=st.t("ww_faellig_titel"), melden=True, schluessel="wasserwechsel_letzter",
            )
            st.speichern_spaeter()
        st.aktualisieren("wasserwechsel")

    # ------------------------------------------------------------------ Werte

    def sortiert(self) -> list[Wasserwechsel]:
        """Neueste zuerst."""
        return sorted(self.eintraege, key=lambda e: (e.datum, e.nummer), reverse=True)

    def liter_von(self, prozent: float) -> float | None:
        """Gewechselte Liter (nur mit Literzahl des Beckens)."""
        return round(self.liter * prozent / 100) if self.liter > 0 else None

    @property
    def letzter(self) -> Wasserwechsel | None:
        """Der jüngste Wasserwechsel."""
        liste = self.sortiert()
        return liste[0] if liste else None

    def tage_seit(self) -> int | None:
        """Tage seit dem letzten Wasserwechsel."""
        letzter = self.letzter
        return None if letzter is None else (self.st.heute() - letzter.datum).days

    def summe(self, tage: int) -> float:
        """Gewechselte Prozent in den letzten ``tage`` Tagen (heute eingeschlossen)."""
        ab = self.st.heute() - timedelta(days=tage - 1)
        return round(sum(e.prozent for e in self.eintraege if e.datum >= ab), 1)

    @property
    def naechster(self) -> date | None:
        """Nächster Wasserwechsel laut Intervall (0 = keine Erinnerung)."""
        intervall = round(self.st.einstellungen[E_WW_INTERVALL])
        letzter = self.letzter
        if intervall <= 0 or letzter is None:
            return None
        return letzter.datum + timedelta(days=intervall)

    def in_tagen(self) -> int | None:
        """Tage bis zum nächsten Wasserwechsel (negativ = überfällig)."""
        return tage_bis(self.naechster, self.st.heute())

    def attribute(self) -> dict[str, Any]:
        """Liste für Dashboard-Tabellen."""
        letzter = self.letzter
        return {
            "prozent": letzter.prozent if letzter else None,
            "liter": self.liter_von(letzter.prozent) if letzter else None,
            "tage_seit": self.tage_seit(),
            "anzahl": len(self.eintraege),
            "naechster": self.naechster.isoformat() if self.naechster else None,
            "eintraege": [
                {"datum": e.datum.isoformat(), "prozent": e.prozent, "liter": self.liter_von(e.prozent)}
                for e in self.sortiert()[:MAX_IN_ATTRIBUTEN]
            ],
        }

    # ------------------------------------------------------------------ Formular

    def neu_text(self) -> str:
        """Auswahl-Eintrag für einen neuen Wasserwechsel."""
        return self.st.t("ww_neu")

    def _texte(self) -> dict[int, str]:
        """Eindeutige Auswahl-Texte je Eintrag: „26.11.2026 – 35 %“ (Datum im Format aus den Einstellungen)."""
        texte: dict[int, str] = {}
        vergeben: set[str] = set()
        for e in self.sortiert():
            text = f"{self.st.datum_text(e.datum)} – {prozent_text(e.prozent, self.st.sprache)} %"
            basis, zaehler = text, 2
            while text in vergeben:
                text = f"{basis} ({zaehler})"
                zaehler += 1
            vergeben.add(text)
            texte[e.nummer] = text
        return texte

    def optionen(self) -> list[str]:
        """Auswahl: neuer Eintrag und alle vorhandenen."""
        return [self.neu_text(), *self._texte().values()]

    def gewaehlt(self) -> str:
        """Aktuelle Auswahl."""
        if self.auswahl is None:
            return self.neu_text()
        return self._texte().get(self.auswahl, self.neu_text())

    def formular_datum(self) -> date:
        """Datum im Formular (Standard: heute)."""
        return self.form_datum or self.st.heute()

    def _eintrag(self, nummer: int | None) -> Wasserwechsel | None:
        return next((e for e in self.eintraege if e.nummer == nummer), None)

    def _aktualisieren(self) -> None:
        self.st.aktualisieren("wasserwechsel")
        self.st.aktualisieren("einstellungen")

    async def async_waehlen(self, option: str) -> None:
        """Eintrag zum Ändern laden – oder Formular für einen neuen leeren."""
        nummer = next((n for n, text in self._texte().items() if text == option), None)
        eintrag = self._eintrag(nummer)
        if eintrag is None:
            self.auswahl = None
            self.form_datum = None
        else:
            self.auswahl = eintrag.nummer
            self.form_datum = eintrag.datum
            self.st.einstellungen[E_WW_PROZENT] = eintrag.prozent
        self._aktualisieren()

    async def async_datum(self, tag: date) -> None:
        """Datum im Formular setzen."""
        self.form_datum = tag
        self._aktualisieren()

    async def async_speichern(self) -> None:
        """Formular übernehmen: neuen Eintrag anlegen oder den gewählten ändern."""
        st = self.st
        prozent = round(float(st.einstellungen[E_WW_PROZENT]), 1)
        datum = self.formular_datum()
        eintrag = self._eintrag(self.auswahl)
        if eintrag is None:
            self.eintraege.append(Wasserwechsel(self.naechste_nummer, datum, prozent))
            self.naechste_nummer += 1
            vorlage = "ww_eingetragen"
        else:
            eintrag.datum, eintrag.prozent = datum, prozent
            vorlage = "ww_geaendert"
        liter = self.liter_von(prozent)
        st.ereignis(
            st.t(vorlage, datum=st.datum_text(datum), prozent=prozent_text(prozent, st.sprache),
                 liter=f" ({zahl_text(liter, st.sprache, 0)} l)" if liter is not None else ""),
            schluessel="wasserwechsel_letzter",
        )
        self.auswahl = None
        self.form_datum = None
        self.gemeldet = None
        st.speichern_spaeter()
        self._aktualisieren()

    async def async_loeschen(self) -> None:
        """Gewählten Eintrag löschen."""
        st = self.st
        eintrag = self._eintrag(self.auswahl)
        if eintrag is None:
            raise st.fehler("ww_nichts_gewaehlt")
        self.eintraege.remove(eintrag)
        st.ereignis(
            st.t("ww_geloescht", datum=st.datum_text(eintrag.datum), prozent=prozent_text(eintrag.prozent, st.sprache)),
            schluessel="wasserwechsel_letzter",
        )
        self.auswahl = None
        self.form_datum = None
        st.speichern_spaeter()
        self._aktualisieren()
