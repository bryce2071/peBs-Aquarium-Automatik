"""Sunriser-Lampen: die Lichtkurve in den Tagesplaner schreiben, damit der Sunriser selbst dimmt.

Der Sunriser (LEDaquaristik) übernimmt eine Helligkeit aus Home Assistant nur etwa eine Minute und kehrt
dann zu seinem Programm zurück. Statt ständig nachzusenden, schreibt die Integration den Tagesverlauf aus
ihrem Lichtplan in den Tagesplaner jedes Kanals (Dienst ``sunriser.set_dayplanner_schedule`` der
Sunriser-Integration) und stellt die Betriebsart der Kanäle auf „Tagesplaner“. Der Sunriser fährt die
Kurve dann selbst – auch wenn Home Assistant einmal nicht läuft.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

#: Domain der Sunriser-Integration
SUNRISER = "sunriser"
#: Betriebsart „Tagesplaner“ (Auswahl-Entität „Manager“ eines Kanals)
TAGESPLANER = "dayplanner"

_KANAL = re.compile(r"^(?P<eintrag>.+)_pwm_(?P<pwm>\d+)$")


@dataclass(frozen=True, slots=True)
class Kanal:
    """Ein Sunriser-Kanal hinter einer dimmbaren Lampe."""

    lampe: str
    pwm: int
    geraet: str | None
    manager: str | None

    def dienstdaten(self) -> dict[str, Any]:
        """Kanal und Gerät für die Dienste der Sunriser-Integration."""
        daten: dict[str, Any] = {"pwm": self.pwm}
        if self.geraet:
            daten["device_id"] = self.geraet
        return daten


def kanaele(hass: HomeAssistant, lampen: Sequence[str]) -> list[Kanal]:
    """Sunriser-Kanäle unter den gewählten Lampen – andere Lampen werden übergangen.

    Das Gerät wird den Diensten nur genannt, wenn es mehrere Sunriser gibt (sonst ist es eindeutig).
    """
    registry = er.async_get(hass)
    mehrere = len([e for e in hass.config_entries.async_entries(SUNRISER) if e.domain == SUNRISER]) > 1
    ergebnis: list[Kanal] = []
    for lampe in lampen:
        eintrag = registry.async_get(lampe)
        if eintrag is None or eintrag.platform != SUNRISER:
            continue
        treffer = _KANAL.match(eintrag.unique_id or "")
        if treffer is None:
            continue
        pwm = int(treffer["pwm"])
        manager = registry.async_get_entity_id("select", SUNRISER, f"{treffer['eintrag']}_pwm_{pwm}_manager")
        ergebnis.append(Kanal(lampe, pwm, eintrag.device_id if mehrere else None, manager))
    return ergebnis


def markierungen(kurve: Sequence[tuple[int, int]]) -> list[dict[str, Any]]:
    """Stützpunkte im Format von ``sunriser.set_dayplanner_schedule`` (Minute 1440 = „24:00“)."""
    return [{"time": f"{minute // 60:02d}:{minute % 60:02d}", "percent": int(prozent)} for minute, prozent in kurve]


def kurve_text(kurve: Sequence[tuple[int, int]]) -> str:
    """„06:00 0 % · 06:05 80 % · 12:59 80 % · 13:00 0 %“ – für Logbuch und Attribute."""
    return " · ".join(f"{m['time']} {m['percent']} %" for m in markierungen(kurve))
