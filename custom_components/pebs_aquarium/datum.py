"""Datumsformat aus den Einstellungen – ohne Home Assistant.

Home Assistant speichert das Datumsformat im Profil (Sprache und „Datumsformat“:
automatisch nach Sprache oder fest Tag-Monat-Jahr, Monat-Tag-Jahr, Jahr-Monat-Tag).
Daraus wird ein ``strftime``-Muster wie ``%d.%m.%Y`` (27.11.2026).
"""

from __future__ import annotations

from datetime import date, datetime

REIHENFOLGEN: tuple[str, ...] = ("DMY", "MDY", "YMD")

#: Zahlen-Datum je Sprache: (Reihenfolge, Trennzeichen) – wie bei der Datumsanzeige der Sprache
_SPRACHEN: dict[str, tuple[str, str]] = {
    **{s: ("DMY", ".") for s in (
        "de", "da", "fi", "nb", "nn", "no", "is", "et", "lv", "ru", "uk", "be", "pl", "ro", "tr", "az", "kk",
        "bg", "sr", "mk", "he", "cs", "sk", "sl", "hr", "bs",
    )},
    **{s: ("DMY", "/") for s in (
        "en-gb", "en-au", "en-nz", "en-ie", "en-in", "en-za", "fr", "es", "it", "pt", "el", "ca", "gl", "eu",
        "vi", "id", "ms", "ga", "cy", "ar", "th", "hi",
    )},
    "nl": ("DMY", "-"),
    **{s: ("YMD", "-") for s in ("sv", "lt", "en-ca", "fr-ca")},
    **{s: ("YMD", "/") for s in ("ja", "zh", "zh-hans", "zh-hant")},
    "hu": ("YMD", ". "),
    "ko": ("YMD", ". "),
    **{s: ("MDY", "/") for s in ("en", "en-us")},
}
_TEILE = {"DMY": ("%d", "%m", "%Y"), "MDY": ("%m", "%d", "%Y"), "YMD": ("%Y", "%m", "%d")}


def _sprache(sprache: str | None) -> tuple[str, str]:
    kennung = (sprache or "").strip().lower().replace("_", "-")
    return _SPRACHEN.get(kennung) or _SPRACHEN.get(kennung.split("-")[0]) or ("YMD", "-")


def datumsformat(sprache: str | None, reihenfolge: str | None = None) -> str:
    """``strftime``-Muster für ein Datum, z. B. ``%d.%m.%Y`` für Deutsch.

    ``reihenfolge`` (DMY, MDY, YMD) ist die feste Wahl im Profil; sonst gilt die der Sprache.
    Das Trennzeichen kommt immer von der Sprache.
    """
    folge, trenner = _sprache(sprache)
    if reihenfolge in REIHENFOLGEN:
        folge = reihenfolge
    muster = trenner.join(_TEILE[folge])
    if trenner == ". ":  # Ungarisch, Koreanisch: „2026. 11. 27.“
        muster += "."
    return muster


def kurzformat(muster: str) -> str:
    """Muster ohne Jahr, z. B. ``%d.%m.`` aus ``%d.%m.%Y`` oder ``%m/%d`` aus ``%m/%d/%Y``."""
    for trenner in (". ", ".", "/", "-"):
        if trenner in muster:
            teile = [t for t in muster.rstrip(".").split(trenner.strip() if trenner == ". " else trenner) if t.strip() and t.strip() != "%Y"]
            kurz = trenner.join(t.strip() for t in teile)
            return kurz + "." if trenner.startswith(".") else kurz
    return muster.replace("%Y", "").strip()


def datum_text(wert: date | datetime | None, muster: str) -> str | None:
    """Datum im gewählten Format; ``None`` bleibt ``None``."""
    if wert is None:
        return None
    return wert.strftime(muster)
