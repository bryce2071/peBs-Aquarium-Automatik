"""Kleine Hilfen ohne Home Assistant: Zahlen, Einheiten, Uhrzeiten, Texte."""

from __future__ import annotations

from datetime import time
import math
import re
from typing import Any


def als_zahl(wert: Any) -> float | None:
    """Zustand als Zahl lesen; „unavailable“, „unknown“, leere Werte usw. ergeben ``None``."""
    if wert is None or isinstance(wert, bool):
        return None
    try:
        ergebnis = float(str(wert).replace(",", ".")) if isinstance(wert, str) else float(wert)
    except (TypeError, ValueError):
        return None
    return ergebnis if math.isfinite(ergebnis) else None


def _einheit(einheit: Any) -> str:
    return str(einheit or "").strip().replace(" ", "")


def energie_in_kwh(wert: Any, einheit: Any) -> float | None:
    """Energiezählerstand in kWh umrechnen (Wh, kWh, MWh)."""
    zahl = als_zahl(wert)
    if zahl is None:
        return None
    e = _einheit(einheit).lower()
    if e in ("wh",):
        return zahl / 1000.0
    if e in ("mwh",):
        return zahl * 1000.0
    if e in ("gwh",):
        return zahl * 1_000_000.0
    return zahl  # kWh oder ohne Einheit


def leistung_in_w(wert: Any, einheit: Any) -> float | None:
    """Leistung in Watt umrechnen (W, kW, MW)."""
    zahl = als_zahl(wert)
    if zahl is None:
        return None
    e = _einheit(einheit)
    if e.lower() == "kw":
        return zahl * 1000.0
    if e == "MW":
        return zahl * 1_000_000.0
    if e == "mW":
        return zahl / 1000.0
    return zahl


def volumen_in_ml(wert: Any, einheit: Any) -> float | None:
    """Flüssigkeitsmenge in Milliliter umrechnen (mL, cL, L, µL)."""
    zahl = als_zahl(wert)
    if zahl is None:
        return None
    e = _einheit(einheit).lower()
    if e in ("l", "liter"):
        return zahl * 1000.0
    if e == "cl":
        return zahl * 10.0
    if e in ("µl", "ul", "μl"):
        return zahl / 1000.0
    return zahl  # mL oder ohne Einheit


def preis_in_eur_kwh(wert: Any, einheit: Any) -> float | None:
    """Strompreis in €/kWh umrechnen (ct/kWh, €/kWh, €/MWh).

    Ohne Einheit gelten Werte über 3 als Cent – 3 €/kWh zahlt niemand.
    """
    zahl = als_zahl(wert)
    if zahl is None or zahl < 0:
        return None
    e = _einheit(einheit).lower()
    if "ct" in e or "cent" in e:
        return zahl / 100.0
    if "mwh" in e:
        return zahl / 1000.0
    if not e and zahl > 3:
        return zahl / 100.0
    return zahl


def zeit_aus_text(wert: Any, standard: time) -> time:
    """Uhrzeit aus „HH:MM“ oder „HH:MM:SS“ lesen."""
    if isinstance(wert, time):
        return wert
    try:
        teile = [int(teil) for teil in str(wert).split(":")]
        return time(*teile[:3])
    except (TypeError, ValueError):
        return standard


def kurzname(text: str, standard: str = "aquarium") -> str:
    """Namen für Entitäts-IDs: Kleinbuchstaben, Umlaute ausgeschrieben, sonst „_“."""
    text = (text or "").strip().lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(alt, neu)
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text or standard


def zahl_text(wert: float | None, sprache: str = "de", stellen: int = 1) -> str:
    """Zahl für Meldungen formatieren (deutsch mit Komma)."""
    if wert is None:
        return "–"
    text = f"{wert:.{stellen}f}"
    return text.replace(".", ",") if sprache.startswith("de") else text


def runden(wert: float | None, stellen: int) -> float | None:
    """Für Zustände runden; ``None`` bleibt ``None``."""
    return None if wert is None else round(wert, stellen)
