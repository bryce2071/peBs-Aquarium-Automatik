"""Dashboard „Aquarium“ für die peBs Aquarium-Automatik erzeugen.

Schreibt ``werkzeuge/dashboard_patch.json`` (JSON-Patch für das Dashboard
``dashboard-aquarium``) und ``werkzeuge/dashboard_ansichten.json`` (nur die
neuen Ansichten, z. B. zum Einfügen in ein anderes Dashboard).

Karten für Teile, die (noch) nicht eingerichtet sind, haben eine
Sichtbarkeitsbedingung: Sie erscheinen von selbst, sobald die Entität existiert.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

P = "aquarium"  # Präfix der Entitäten (Name des Aquariums)


def e(domain: str, key: str) -> str:
    return f"{domain}.{P}_{key}"


def da(entity: str) -> dict[str, Any]:
    """Sichtbar, sobald es die Entität gibt (fehlende gelten als „unavailable“)."""
    return {"condition": "state", "entity": entity, "state_not": "unavailable"}


def fehlt(entity: str) -> dict[str, Any]:
    return {"condition": "state", "entity": entity, "state": "unavailable"}


def an(entity: str) -> dict[str, Any]:
    return {"condition": "state", "entity": entity, "state": "on"}


def aus(entity: str) -> dict[str, Any]:
    return {"condition": "state", "entity": entity, "state": "off"}


def irgendeins(*entities: str) -> dict[str, Any]:
    return {"condition": "or", "conditions": [da(x) for x in entities]}


def kopf(text: str, icon: str, badges: list[dict[str, Any]] | None = None, stil: str = "title") -> dict[str, Any]:
    karte: dict[str, Any] = {"type": "heading", "heading": text, "icon": icon}
    if stil != "title":
        karte["heading_style"] = stil
    if badges:
        karte["badges"] = badges
    return karte


def alarm_badge(entity: str, name: str, farbe: str = "red") -> dict[str, Any]:
    return {
        "type": "entity",
        "entity": entity,
        "name": name,
        "show_name": True,
        "show_state": False,
        "show_icon": True,
        "color": farbe,
        "visibility": [an(entity)],
    }


def kachel(
    entity: str,
    name: str,
    breite: int | str = 6,
    *,
    icon: str | None = None,
    features: list[dict[str, Any]] | None = None,
    sichtbar: list[dict[str, Any]] | None = None,
    tap: dict[str, Any] | None = None,
    inhalt: list[str] | None = None,
) -> dict[str, Any]:
    karte: dict[str, Any] = {"type": "tile", "entity": entity, "name": name}
    if breite != 6:  # Kacheln sind von sich aus 6 Spalten breit
        karte["grid_options"] = {"columns": breite}
    if icon:
        karte["icon"] = icon
    if features:
        karte["features"] = features
    if sichtbar:
        karte["visibility"] = sichtbar
    if tap:
        karte["tap_action"] = tap
    if inhalt:
        karte["state_content"] = inhalt
    return karte


def taste(entity: str, name: str, frage: str | None, breite: int | str = 6, *, icon: str | None = None,
          sichtbar: list[dict[str, Any]] | None = None, inhalt: list[str] | None = None) -> dict[str, Any]:
    """Kachel für eine Taste – drücken, mit Rückfrage, wenn ``frage`` gesetzt ist."""
    aktion: dict[str, Any] = {
        "action": "perform-action",
        "perform_action": "button.press",
        "target": {"entity_id": entity},
    }
    if frage:
        aktion["confirmation"] = {"text": frage}
    karte = kachel(entity, name, breite, icon=icon, sichtbar=sichtbar, tap=aktion,
                   inhalt=["last_changed"] if inhalt is None else inhalt)
    karte["icon_tap_action"] = aktion
    return karte


def markdown(inhalt: str, *, sichtbar: list[dict[str, Any]] | None = None, breite: int | str = "full",
             titel: str | None = None) -> dict[str, Any]:
    karte: dict[str, Any] = {"type": "markdown", "content": inhalt, "grid_options": {"columns": breite}}
    if titel:
        karte["title"] = titel
    if sichtbar:
        karte["visibility"] = sichtbar
    return karte


def verknuepfung(text: str, pfad: str, icon: str, beschreibung: str | None = None, breite: int | str = 6) -> dict[str, Any]:
    """Shortcut-Karte, die eine Seite öffnet."""
    karte: dict[str, Any] = {
        "type": "shortcut",
        "label": text,
        "icon": icon,
        "tap_action": {"action": "navigate", "navigation_path": pfad},
        "grid_options": {"columns": breite},
    }
    if beschreibung:
        karte["description"] = beschreibung
    return karte


def zahl(entity: str, name: str, breite: int | str = 12, stil: str = "buttons", *,
         sichtbar: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return kachel(entity, name, breite, features=[{"type": "numeric-input", "style": stil}], sichtbar=sichtbar)


def hinweis(text: str, sichtbar: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "markdown", "content": text, "visibility": sichtbar, "grid_options": {"columns": "full"}}


def abschnitt(karten: list[dict[str, Any]], sichtbar: list[dict[str, Any]] | None = None,
              spalten: int | None = None) -> dict[str, Any]:
    a: dict[str, Any] = {"type": "grid", "cards": karten}
    if sichtbar:
        a["visibility"] = sichtbar
    if spalten:
        a["column_span"] = spalten
    return a


def ansicht(titel: str, pfad: str, icon: str, abschnitte: list[dict[str, Any]]) -> dict[str, Any]:
    return {"title": titel, "path": pfad, "icon": icon, "type": "sections", "max_columns": 3, "sections": abschnitte}


# ---------------------------------------------------------------------------- Entitäten

WASSER = e("sensor", "wassertemperatur")
STATUS = e("sensor", "status")
T_MIN = e("number", "mindesttemperatur")
T_MAX = e("number", "hoechsttemperatur")
PUMPE = e("switch", "filterpumpe")
CO2 = e("switch", "co2")
FUTTER = e("switch", "futterpause")
WARTUNG = e("switch", "wartung")
FILTER = e("sensor", "filterreinigung")
HEIZ_MODUS = e("select", "heizstab_modus")
KUEHL_MODUS = e("select", "kuehlung_modus")
JEBAO = "aquarium_jebao2026_01_03"
S18_LEISTUNG = "sensor.aquarium_s18_aquarium_leistung"
S18_VERBRAUCH = "sensor.aquarium_s18_aquarium_consumption"

ALARME = [
    alarm_badge(e("binary_sensor", "temperaturalarm"), "Temperatur"),
    alarm_badge(e("binary_sensor", "sensorstoerung"), "Sensor"),
    alarm_badge(e("binary_sensor", "leckage"), "Leck"),
    alarm_badge(e("binary_sensor", "nicht_erreichbar"), "Offline", "orange"),
    alarm_badge(e("binary_sensor", "filterpumpe_stoerung"), "Pumpe"),
    alarm_badge(e("binary_sensor", "filterreinigung_faellig"), "Filter", "amber"),
    alarm_badge(e("binary_sensor", "wasserstand_niedrig"), "Wasserstand", "amber"),
]

GERAETE = {
    "heizstab": "Heizstab",
    "kuehlung": "Kühlung",
    "beleuchtung": "Licht",
    "filterpumpe": "Filterpumpe",
    "co2": "CO2",
}

LICHT = e("switch", "beleuchtung")
LICHT_AUTOMATIK = e("switch", "lichtautomatik")
CO2_AUTOMATIK = e("switch", "co2_automatik")
LICHT_PLAN = e("sensor", "licht_plan")
LICHT_GLEICH = e("switch", "licht_alle_gleich")
CO2_PLAN = e("sensor", "co2_plan")
WW_LETZTER = e("sensor", "wasserwechsel_letzter")
WW_TAGE = e("sensor", "wasserwechsel_tage_seit")

#: Seite der Integration (dort „Konfigurieren“)
INTEGRATION = "/config/integrations/integration/pebs_aquarium"
DASHBOARD = "/dashboard-aquarium"

EINSTELLUNGEN_BADGE = {
    "type": "button",
    "icon": "mdi:cog",
    "tap_action": {"action": "navigate", "navigation_path": INTEGRATION},
}


# ---------------------------------------------------------------------------- Vorlagen (Markdown mit Jinja)

#: Datumsformate aus den Einstellungen – die Integration liefert sie als Attribut (Ersatz, solange sie fehlen)
DATUMSFORMAT = (
    f"{{%- set df = state_attr('{WW_LETZTER}', 'datumsformat') or '%d.%m.%Y' -%}}"
    f"{{%- set dk = state_attr('{WW_LETZTER}', 'datumsformat_kurz') or '%d.%m.' -%}}"
)

def _dez(ausdruck: str, stellen: int = 1) -> str:
    """Zahl mit Komma statt Punkt."""
    return f"({ausdruck}) | round({stellen}) | string | replace('.', ',')"


#: Makro: Plantext „06:00–13:00, 15:00–23:30“ → 24 Zeichen, eines je Stunde (halbe Stunden als halber Block)
_BALKEN = (
    "{%- macro balken(plan) -%}"
    "{%- set teile = [] if plan in ['unknown', 'unavailable', 'none', ''] else plan.split(', ') -%}"
    "{%- set ns = namespace(z='') -%}"
    "{%- for h in range(24) -%}"
    "{%- set m = namespace(a=false, b=false) -%}"
    "{%- for t in teile -%}"
    "{%- set vb = t.split('–') -%}"
    "{%- if vb | count == 2 -%}"
    "{%- set von = (vb[0][:2] | int) * 60 + (vb[0][3:5] | int) -%}"
    "{%- set bis = (vb[1][:2] | int) * 60 + (vb[1][3:5] | int) -%}"
    "{%- set bis = 1440 if bis <= von else bis -%}"
    "{%- if von <= h * 60 + 15 < bis %}{% set m.a = true %}{% endif -%}"
    "{%- if von <= h * 60 + 45 < bis %}{% set m.b = true %}{% endif -%}"
    "{%- endif -%}"
    "{%- endfor -%}"
    "{%- set ns.z = ns.z ~ ('█' if m.a and m.b else '▌' if m.a else '▐' if m.b else '·') -%}"
    "{%- endfor -%}"
    "{{- ns.z -}}"
    "{%- endmacro -%}"
)


def _plan_zeile(sensor: str, symbol: str, name: str, dauer: str) -> str:
    return (
        f"{{% set p = states('{sensor}') %}}"
        f"{{% if p != 'unavailable' %}}{symbol} **{name}** {{{{ p if p not in ['unknown', 'none', ''] else 'aus' }}}}"
        f" · {{{{ {_dez(dauer)} }}}} h"
        f"{{% set n = state_attr('{sensor}', 'naechste_schaltung') %}}"
        "{% if n %} · nächste Schaltung "
        "{{ 'morgen ' if as_timestamp(n) | timestamp_custom('%d') != now().strftime('%d') else '' }}"
        "{{ as_timestamp(n) | timestamp_custom('%H:%M') }}{% endif %}  \n{% endif %}"
    )


#: Tagesablauf: Zeitleiste für Licht und CO2 mit Markierung „jetzt“
TAGESABLAUF = _BALKEN + (
    f"{{%- set lp = states('{LICHT_PLAN}') -%}}"
    f"{{%- set cp = states('{CO2_PLAN}') -%}}"
    f"{{%- set wt = state_attr('{LICHT_PLAN}', 'werktag') -%}}"
    "{%- set jetzt = now() -%}"
    "**Heute**{{ '' if wt is none else (' · Werktag' if wt else ' · Wochenende') }}\n"
    "```text\n"
    "{{ ' ' * (7 + jetzt.hour) }}▼ {{ jetzt.strftime('%H:%M') }}\n"
    "{% if lp != 'unavailable' %}Licht  {{ balken(lp) }}\n{% endif %}"
    "{% if cp != 'unavailable' %}CO2    {{ balken(cp) }}\n{% endif %}"
    "       0     6     12    18    24\n"
    "```\n"
    + _plan_zeile(LICHT_PLAN, "💡", "Licht", f"states('{e('sensor', 'licht_dauer')}') | float(0)")
    + _plan_zeile(CO2_PLAN, "🫧", "CO2", f"state_attr('{CO2_PLAN}', 'dauer_heute') or 0")
    + f"{{% set ml = state_attr('{LICHT_PLAN}', 'morgen') %}}{{% set mc = state_attr('{CO2_PLAN}', 'morgen') %}}"
    f"{{% if (ml is not none and ml != state_attr('{LICHT_PLAN}', 'heute'))"
    f" or (mc is not none and mc != state_attr('{CO2_PLAN}', 'heute')) %}}"
    "Morgen anders: {% if ml is not none %}Licht {{ ml or 'aus' }}{% endif %}"
    "{% if mc is not none %}{{ ' · ' if ml is not none else '' }}CO2 {{ mc or 'aus' }}{% endif %}{% endif %}"
)

#: Pflegeplan: was steht wann an (Filter, Wasserwechsel, Dünger, Nachfüllvorrat)
PFLEGEPLAN = DATUMSFORMAT + (
    "{%- set heute = now().date() -%}"
    "{%- set leer = ['unknown', 'unavailable', 'none', ''] -%}"
    "{%- macro balken(teil, ganz) -%}"
    "{%- set anteil = (teil / ganz) if ganz else 0 -%}"
    "{%- set n = [0, [(anteil * 10) | round(0, 'floor') | int, 10] | min] | max -%}"
    "{{- '█' * n ~ '░' * (10 - n) }} {{ [0, (anteil * 100) | round | int] | max }} %"
    "{%- endmacro -%}"
    "{%- macro tag(text) -%}{{ strptime(text, '%Y-%m-%d').strftime(df) if text else '–' }}{%- endmacro -%}"
    "{%- macro in_tagen(n) -%}"
    "{{ 'heute' if n == 0 else 'morgen' if n == 1 else ('vor ' ~ (-n) ~ ' Tagen') if n < 0 else 'in ' ~ n ~ ' Tagen' }}"
    "{%- endmacro -%}"
    "{%- set ns = namespace(zeilen=[]) -%}"
    f"{{%- set f = '{FILTER}' -%}}"
    "{%- if states(f) not in leer and state_attr(f, 'naechste') -%}"
    "{%- set z = state_attr(f, 'zuletzt') -%}"
    "{%- set nd = strptime(state_attr(f, 'naechste'), '%Y-%m-%d').date() -%}"
    "{%- set zd = strptime(z, '%Y-%m-%d').date() if z else none -%}"
    "{%- set matte = state_attr(f, 'naechste_matte') -%}"
    "{%- set ns.zeilen = ns.zeilen + ['| 🧽 ' ~ ('Filtermatte ' ~ matte if matte else 'Filter') ~ ' | '"
    " ~ (balken((heute - zd).days, (nd - zd).days) if zd else '–') ~ ' | ' ~ tag(state_attr(f, 'naechste'))"
    " ~ ' · ' ~ in_tagen((nd - heute).days) ~ ' |'] -%}"
    "{%- endif -%}"
    f"{{%- set w = '{WW_LETZTER}' -%}}"
    "{%- if states(w) != 'unavailable' -%}"
    "{%- set seit = state_attr(w, 'tage_seit') -%}"
    "{%- set nx = state_attr(w, 'naechster') -%}"
    f"{{%- set iv = states('{e('number', 'wasserwechsel_intervall')}') | float(0) -%}}"
    "{%- set stand = ('zuletzt ' ~ in_tagen(-seit) ~ ' (' ~ ('%g' | format(state_attr(w, 'prozent') | float(0))) | replace('.', ',') ~ ' %)')"
    " if seit is not none else 'noch keiner eingetragen' -%}"
    "{%- set ns.zeilen = ns.zeilen + ['| 💧 Wasserwechsel | ' ~ (balken(seit, iv) ~ ' · ' if seit is not none and iv > 0 else '')"
    " ~ stand ~ ' | ' ~ ((tag(nx) ~ ' · ' ~ in_tagen((strptime(nx, '%Y-%m-%d').date() - heute).days)) if nx else '–') ~ ' |'] -%}"
    "{%- endif -%}"
    "{%- for n in range(1, 5) -%}"
    f"{{%- set s = 'sensor.{P}_duenger_' ~ n ~ '_reicht_noch' -%}}"
    "{%- if states(s) not in leer -%}"
    "{%- set name = state_attr(s, 'friendly_name') | replace(device_attr(device_id(s), 'name') ~ ' ', '')"
    " | replace(' reicht noch', '') -%}"
    "{%- set tage = states(s) | float(0) | round | int -%}"
    "{%- set ns.zeilen = ns.zeilen + ['| 🧪 ' ~ name ~ ' | reicht noch ' ~ tage ~ ' Tage | '"
    " ~ (heute + timedelta(days=tage)).strftime(df) ~ ' |'] -%}"
    "{%- endif -%}"
    "{%- endfor -%}"
    f"{{%- set v = '{e('sensor', 'nachfuellen_vorrat')}' -%}}"
    "{%- if states(v) not in leer -%}"
    "{%- set ns.zeilen = ns.zeilen + ['| 🚰 Nachfüllvorrat | ' ~ states(v) ~ ' '"
    " ~ (state_attr(v, 'unit_of_measurement') or '') ~ ' | – |'] -%}"
    "{%- endif -%}"
    "| Aufgabe | Stand | fällig |\n|:--|:--|:--|\n"
    "{{ ns.zeilen | join('\\n') }}"
)

#: Liste der Wasserwechsel mit Abstand, Schnitt und Monatssummen
WASSERWECHSEL_LISTE = DATUMSFORMAT + (
    f"{{%- set e = state_attr('{WW_LETZTER}', 'eintraege') or [] -%}}"
    "{%- if e | count == 0 -%}"
    "Noch kein Wasserwechsel eingetragen – oben **Neuer Wasserwechsel** wählen, Datum und Menge einstellen "
    "und **Speichern** tippen."
    "{%- else -%}"
    "{%- set ns = namespace(zeilen=[], abstaende=[], monate=[]) -%}"
    "{%- for x in e -%}"
    "{%- set d = strptime(x.datum, '%Y-%m-%d') -%}"
    "{%- set vor = e[loop.index] if loop.index < e | count else none -%}"
    "{%- set abstand = (d - strptime(vor.datum, '%Y-%m-%d')).days if vor else none -%}"
    "{%- if abstand is not none %}{% set ns.abstaende = ns.abstaende + [abstand] %}{% endif -%}"
    "{%- set ns.monate = ns.monate + [x.datum[:7]] -%}"
    "{%- set ns.zeilen = ns.zeilen + ['| ' ~ d.strftime(df) ~ ' | ' ~ ('%g' | format(x.prozent | float(0)) | replace('.', ','))"
    " ~ ' % | ' ~ ((x.liter | round | int ~ ' l') if x.liter else '–') ~ ' | '"
    " ~ ((abstand ~ ' Tage') if abstand is not none else '–') ~ ' |'] -%}"
    "{%- endfor -%}"
    "{%- set mn = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'] -%}"
    "{%- set ns2 = namespace(teile=[]) -%}"
    "{%- for m in (ns.monate | unique | list)[:6] -%}"
    "{%- set im = e | selectattr('datum', 'match', m) | list -%}"
    "{%- set ns2.teile = ns2.teile + [mn[(m[5:7] | int) - 1] ~ ' ' ~ m[2:4] ~ ': **' ~ im | count ~ '×** '"
    " ~ (im | map(attribute='prozent') | sum | round | int) ~ ' %'] -%}"
    "{%- endfor -%}"
    "{%- if ns.abstaende %}Im Schnitt alle **"
    "{{ (ns.abstaende | sum / ns.abstaende | count) | round(1) | string | replace('.', ',') }} Tage** · {% endif -%}"
    "{{ ns2.teile | join(' · ') }}\n\n"
    "| Datum | Menge | Liter | Abstand |\n|:--|--:|--:|--:|\n"
    "{{ ns.zeilen | join('\\n') }}"
    "{%- endif -%}"
)

#: Wärmebilanz: Raum, Abkühlung, Prognose bei Heizungsausfall, Heizstab-Anteil
WAERMEBILANZ = DATUMSFORMAT + (
    "{%- set leer = ['unknown', 'unavailable', 'none', ''] -%}"
    f"{{%- set w = states('{WASSER}') | float(none) -%}}"
    f"{{%- set a = '{e('sensor', 'abkuehlrate')}' -%}}"
    "{%- set r = state_attr(a, 'raumtemperatur') -%}"
    "{%- set ns = namespace(z=[]) -%}"
    "{%- if w is not none and r is not none -%}"
    f"{{%- set ns.z = ns.z + ['🌡️ Wasser **' ~ {_dez('w')} ~ ' °C** · Raum ' ~ {_dez('r')} ~ ' °C → '"
    f" ~ {_dez('w - r')} ~ ' K Unterschied'] -%}}"
    "{%- endif -%}"
    "{%- if states(a) not in leer -%}"
    f"{{%- set ns.z = ns.z + ['❄️ Ohne Heizung kühlt das Wasser um **' ~ {_dez('states(a) | float', 2)}"
    " ~ ' K/h** ab (gelernt aus ' ~ state_attr(a, 'messungen') ~ ' Messungen).'] -%}"
    f"{{%- set m = states('{e('sensor', 'minimum_erreicht')}') -%}}"
    "{%- if m not in leer -%}"
    "{%- set ns.z = ns.z + ['⏱️ Fiele der Heizstab jetzt aus, wäre die Mindesttemperatur etwa **'"
    " ~ as_timestamp(m) | timestamp_custom(dk ~ ' um %H:%M') ~ '** erreicht.'] -%}"
    "{%- endif -%}"
    "{%- else -%}"
    "{%- set ns.z = ns.z + ['❄️ Die **Abkühlrate** wird noch gelernt: Dazu müssen Heizstab und Kühlung mindestens eine "
    "Stunde aus sein und das Wasser dabei um mindestens 0,2 K fallen'"
    " ~ (' – eine Messung läuft gerade.' if state_attr(a, 'messung_laeuft') else '.')] -%}"
    "{%- endif -%}"
    f"{{%- set h = '{e('sensor', 'heizstab_laufzeit_tag')}' -%}}"
    "{%- if states(h) not in leer -%}"
    "{%- set seit = (now().hour * 60 + now().minute) / 60 -%}"
    f"{{%- set ns.z = ns.z + ['🔥 Heizstab heute **' ~ {_dez('states(h) | float')} ~ ' h** an'"
    " ~ ((' (' ~ ((states(h) | float / seit) * 100) | round | int ~ ' % der Zeit seit Mitternacht)') if seit > 0 else '')] -%}"
    "{%- endif -%}"
    "{{ ns.z | join('\\n\\n') }}"
)

#: Beleuchtungsdauer: heute, Woche, Monat, Jahr – mit Vorperiode und Durchschnitt je Tag
BELEUCHTUNGSDAUER = (
    "{%- macro h(x) -%}{{ '–' if x is none else ((x | float(0)) | round(1) | string | replace('.', ',') ~ ' h') }}{%- endmacro -%}"
    "{%- set zeilen = [('tag', 'Heute', 'gestern'), ('woche', 'Diese Woche', 'Vorwoche'), "
    "('monat', 'Dieser Monat', 'Vormonat'), ('jahr', 'Dieses Jahr', 'Vorjahr')] -%}"
    "| | Stunden | davor | Ø pro Tag |\n|:--|--:|--:|--:|\n"
    "{%- for art, name, vor in zeilen -%}"
    f"{{%- set s = 'sensor.{P}_beleuchtungsdauer_' ~ art -%}}"
    "{%- if states(s) not in ['unknown', 'unavailable'] %}\n| {{ name }} | **{{ h(states(s)) }}** | "
    "{{ vor }} {{ h(state_attr(s, 'vorperiode')) }} | "
    "{{ ('Plan ' ~ h(state_attr(s, 'laut_plan'))) if art == 'tag' else h(state_attr(s, 'schnitt_pro_tag')) }} |"
    "{%- endif -%}"
    "{%- endfor %}\n\n"
    "<small>Gemessen: Zeit, in der mindestens ein Kanal leuchtet. Ø pro Tag zählt nur volle Tage.</small>"
)

#: Hinweis zur Schreibweise der Pläne
PLAN_HILFE = (
    "<small>Mehrere Zeiten mit Komma trennen, z. B. `06:00–13:00, 15:00–23:30` (auch `6.00 bis 13.00`). "
    "`SA` und `SU` stehen für den echten Sonnenauf- und -untergang, `24:00` für Mitternacht; leer oder `aus` "
    "= den ganzen Tag aus. Das Licht wird immer gedimmt: morgens und abends mit Sonnenauf- und -untergang, "
    "bei Pausen dazwischen mit der Dimmzeit.</small>"
)

#: Hinweis, wer das Licht schaltet (Sunriser mit übertragenem Plan, Automatik oder eigenes Programm der Lampe)
LICHT_HINWEIS = (
    f"{{% if state_attr('{LICHT_PLAN}', 'sunriser_uebertragung') %}}"
    "✅ **Der Sunriser fährt den Lichtplan selbst** (Tagesplaner) – auch wenn Home Assistant einmal nicht läuft. "
    "Änderungen an Plan, Helligkeit und Dimmzeiten werden sofort übertragen; Licht von Hand geht weiterhin."
    f"{{% if state_attr('{LICHT_PLAN}', 'sunriser_kurve') %}}<br><small>Kurve heute: "
    f"{{{{ state_attr('{LICHT_PLAN}', 'sunriser_kurve') }}}}</small>{{% endif %}}"
    f"{{% if state_attr('{LICHT_PLAN}', 'sunriser_fehler') %}}<br>⚠️ Übertragung fehlgeschlagen: "
    f"{{{{ state_attr('{LICHT_PLAN}', 'sunriser_fehler') }}}} – die Integration versucht es in ein paar Minuten "
    "erneut.{% endif %}"
    f"{{% elif is_state('{LICHT_AUTOMATIK}', 'on') %}}"
    "⚠️ **Lichtautomatik an:** Schalte das eigene Programm der Lampe aus – sonst überschreibt es die Helligkeit, "
    "die die Automatik vorgibt. Beim Sunriser geht das von selbst mit „Lichtplan in den Sunriser übertragen“ "
    "(Einstellungen → Beleuchtung)."
    "{% else %}"
    "ℹ️ **Lichtautomatik aus:** Die Lampe schaltet mit ihrem eigenen Programm. Trag den Lichtplan trotzdem so ein, "
    "wie sie schaltet"
    f"{{% if states('{e('number', 'co2_vorlauf')}') not in ['unknown', 'unavailable'] %}}"
    f" – CO2 richtet sich danach (an {{{{ states('{e('number', 'co2_vorlauf')}') | int }}}} min vor Licht an, "
    f"aus {{{{ states('{e('number', 'co2_frueher_aus')}') | int }}}} min vor Licht aus)"
    "{% endif %}."
    "{% endif %}"
)

#: Strom: Anteil des Heizstabs am ganzen Aquarium heute
HEIZSTAB_ANTEIL = (
    f"{{% set g = states('{e('sensor', 'gesamt_energie_tag')}') | float(0) %}}"
    f"{{% set h = states('{e('sensor', 'heizstab_energie_tag')}') | float(0) %}}"
    "{% if g > 0 %}🔥 Davon Heizstab heute: **{{ (h / g * 100) | round | int }} %** "
    f"({{{{ {_dez('h', 2)} }}}} von {{{{ {_dez('g', 2)} }}}} kWh){{% endif %}}"
)


def plan_karte(titel: str, eintraege: list[tuple[str, str]]) -> dict[str, Any]:
    """Pläne als Textfelder – direkt in der Karte bearbeitbar."""
    return {
        "type": "entities",
        "title": titel,
        "entities": [{"entity": eid, "name": name, "icon": "mdi:calendar-clock"} for eid, name in eintraege],
        "visibility": [da(eintraege[0][0])],
        "grid_options": {"columns": "full"},
    }


# ---------------------------------------------------------------------------- Übersicht (neuer Abschnitt)

def uebersicht_abschnitt() -> dict[str, Any]:
    return abschnitt([
        kopf("Aquarium-Automatik", "mdi:fishbowl-outline", [*ALARME, EINSTELLUNGEN_BADGE]),
        kachel(WASSER, "Wasser", 6, features=[{"type": "trend-graph", "hours_to_show": 24}]),
        kachel(STATUS, "Status", 6, icon="mdi:list-status"),
        kachel(HEIZ_MODUS, "Heizstab", 6, features=[{"type": "select-options"}], sichtbar=[da(HEIZ_MODUS)]),
        kachel(KUEHL_MODUS, "Kühlung", 6, features=[{"type": "select-options"}], sichtbar=[da(KUEHL_MODUS)]),
        kachel(PUMPE, "Filterpumpe", 6),
        kachel(CO2, "CO2", 6),
        kachel(LICHT, "Licht", 6, sichtbar=[da(LICHT)]),
        kachel(e("sensor", "beleuchtungsdauer_tag"), "Licht heute", 6, icon="mdi:sun-clock",
               sichtbar=[da(e("sensor", "beleuchtungsdauer_tag"))],
               tap={"action": "navigate", "navigation_path": f"{DASHBOARD}/licht-co2"}),
        kachel(FUTTER, "Futterpause", 6, icon="mdi:food-drumstick", sichtbar=[da(FUTTER)]),
        kachel(WARTUNG, "Wartung", 6, icon="mdi:wrench"),
        kachel(FILTER, "Filter reinigen", 6, icon="mdi:air-filter"),
        kachel(WW_TAGE, "Wasserwechsel vor", 6, icon="mdi:water-sync", sichtbar=[da(WW_TAGE)],
               tap={"action": "navigate", "navigation_path": f"{DASHBOARD}/pflege"}),
        kachel(e("sensor", "gesamt_kosten_monat"), "Strom Monat", 6, sichtbar=[da(e("sensor", "gesamt_kosten_monat"))]),
        markdown(TAGESABLAUF, sichtbar=[irgendeins(LICHT_PLAN, CO2_PLAN)]),
        verknuepfung("Einstellungen", INTEGRATION, "mdi:cog", "Aquarium-Automatik konfigurieren", "full"),
    ])


# ---------------------------------------------------------------------------- Temperatur

def ansicht_temperatur() -> dict[str, Any]:
    keine_regelung = [fehlt(HEIZ_MODUS), fehlt(KUEHL_MODUS)]
    verlauf = abschnitt([
        kopf("Wassertemperatur", "mdi:thermometer-water"),
        kachel(WASSER, "Wasser", 6),
        kachel(STATUS, "Status", 6, icon="mdi:list-status"),
        kachel(e("sensor", "aufheizprognose"), "Ziel erreicht", 6, sichtbar=[da(e("sensor", "aufheizprognose"))]),
        kachel(e("sensor", "aufheizrate"), "Aufheizrate", 6, sichtbar=[da(e("sensor", "aufheizrate"))]),
        {
            "type": "history-graph",
            "title": "Letzte 48 Stunden",
            "hours_to_show": 48,
            "entities": [
                {"entity": WASSER, "name": "Wasser"},
                {"entity": T_MIN, "name": "Min"},
                {"entity": T_MAX, "name": "Max"},
            ],
            "grid_options": {"columns": "full", "rows": 5},
        },
        {
            "type": "statistics-graph",
            "title": "Tageswerte (30 Tage)",
            "entities": [{"entity": WASSER, "name": "Wasser"}],
            "stat_types": ["min", "mean", "max"],
            "period": "day",
            "days_to_show": 30,
            "chart_type": "line",
            "grid_options": {"columns": "full", "rows": 5},
        },
    ])
    regelung = abschnitt([
        kopf("Regelung", "mdi:tune-vertical"),
        zahl(T_MIN, "Mindesttemperatur"),
        zahl(T_MAX, "Höchsttemperatur"),
        kachel(HEIZ_MODUS, "Heizstab", "full", features=[{"type": "select-options"}], sichtbar=[da(HEIZ_MODUS)]),
        kachel(KUEHL_MODUS, "Kühlung", "full", features=[{"type": "select-options"}], sichtbar=[da(KUEHL_MODUS)]),
        kachel(e("binary_sensor", "heizstab_laeuft"), "Heizt", 6, sichtbar=[da(e("binary_sensor", "heizstab_laeuft"))]),
        kachel(e("binary_sensor", "kuehlung_laeuft"), "Kühlt", 6, sichtbar=[da(e("binary_sensor", "kuehlung_laeuft"))]),
        zahl(e("number", "hysterese_heizen"), "Hysterese Heizen", sichtbar=[da(e("number", "hysterese_heizen"))]),
        zahl(e("number", "hysterese_kuehlen"), "Hysterese Kühlen", sichtbar=[da(e("number", "hysterese_kuehlen"))]),
        hinweis(
            "**Heizstab und Kühllüfter sind noch nicht zugeordnet.** Die Automatik überwacht die Temperatur, "
            "regelt aber erst, wenn du unter *Einstellungen → Geräte & Dienste → peBs Aquarium-Automatik → "
            "Konfigurieren → Heizstab und Kühlung* die Steckdosen auswählst.",
            keine_regelung,
        ),
    ])
    sicherheit = abschnitt([
        kopf("Sicherheit", "mdi:shield-check"),
        kachel(e("binary_sensor", "sensorstoerung"), "Sensorstörung", 6),
        kachel(e("binary_sensor", "temperaturalarm"), "Temperaturalarm", 6),
        kachel(e("binary_sensor", "sensoren_uneinig"), "Sensoren uneinig", 6,
               sichtbar=[da(e("binary_sensor", "sensoren_uneinig"))]),
        kachel(e("binary_sensor", "heizung_unwirksam"), "Heizung unwirksam", 6,
               sichtbar=[da(e("binary_sensor", "heizung_unwirksam"))]),
        {
            "type": "markdown",
            "grid_options": {"columns": "full"},
            "content": (
                DATUMSFORMAT
                + "{% set s = 'sensor.aquarium_status' %}"
                "{% set g = {'sensorausfall': 'Sensor ausgefallen', 'wartung': 'Wartung', 'leckage': 'Leckage', "
                "'messwert_fehlt': 'kein Messwert', 'unter_min': 'unter Mindesttemperatur', "
                "'ueber_max': 'über Höchsttemperatur', 'ziel_erreicht': 'Ziel erreicht', "
                "'wechselsperre': 'Wechselsperre', 'hoechsttemperatur': 'Höchsttemperatur erreicht', "
                "'mindesttemperatur': 'Mindesttemperatur erreicht', 'manuell_ein': 'von Hand ein', "
                "'manuell_aus': 'von Hand aus', 'im_bereich': 'im Sollbereich', "
                "'nicht_eingerichtet': 'nicht eingerichtet'} %}"
                "{% set v = {'nicht_verfuegbar': 'nicht verfügbar', 'ausserhalb': 'außerhalb des Bereichs', "
                "'raum': 'zu weit von der Raumtemperatur', 'sprung': 'unplausibler Sprung', 'veraltet': 'veraltet'} %}"
                "**Regelung:** {{ g.get(state_attr(s, 'grund'), state_attr(s, 'grund')) }}  \n"
                "Heizen bis **{{ state_attr(s, 'heizen_bis') }} °C** · Kühlen ab **{{ state_attr(s, 'kuehlen_bis') }} °C**"
                "{% set w = state_attr(s, 'zuletzt_verworfen') %}"
                "{% if w %}  \nZuletzt verworfen: {{ w.wert }} °C – {{ v.get(w.grund, w.grund) }} "
                "({{ as_timestamp(w.zeit) | timestamp_custom(dk ~ ' %H:%M') }}){% endif %}"
            ),
        },
    ])
    abk = e("sensor", "abkuehlrate")
    abkuehlung = abschnitt([
        kopf("Abkühlung & Prognose", "mdi:snowflake-thermometer"),
        kachel(abk, "Abkühlrate", 6, icon="mdi:thermometer-chevron-down", sichtbar=[da(abk)]),
        kachel(e("sensor", "minimum_erreicht"), "Ohne Heizung bei Minimum", 6, icon="mdi:clock-alert-outline",
               sichtbar=[da(e("sensor", "minimum_erreicht"))]),
        kachel(e("sensor", "kuehlrate"), "Kühlrate (Lüfter)", 6, icon="mdi:fan", sichtbar=[da(e("sensor", "kuehlrate"))]),
        kachel(e("sensor", "heizstab_laufzeit_tag"), "Heizstab heute", 6, icon="mdi:timer-outline",
               sichtbar=[da(e("sensor", "heizstab_laufzeit_tag"))]),
        markdown(WAERMEBILANZ),
    ], sichtbar=[da(abk)])
    return ansicht("Temperatur", "temperatur", "mdi:thermometer-water", [verlauf, regelung, abkuehlung, sicherheit])


# ---------------------------------------------------------------------------- Strom und Kosten

def ansicht_strom() -> dict[str, Any]:
    g = lambda k: e("sensor", f"gesamt_{k}")  # noqa: E731
    gesamt = abschnitt([
        kopf("Ganzes Aquarium", "mdi:lightning-bolt"),
        kachel(S18_LEISTUNG, "Leistung jetzt", "full", features=[{"type": "trend-graph", "hours_to_show": 24}]),
        kachel(g("energie_tag"), "Heute", 6, sichtbar=[da(g("energie_tag"))]),
        kachel(g("kosten_tag"), "Kosten heute", 6, sichtbar=[da(g("kosten_tag"))]),
        kachel(g("energie_monat"), "Monat", 6, sichtbar=[da(g("energie_monat"))]),
        kachel(g("kosten_monat"), "Kosten Monat", 6, sichtbar=[da(g("kosten_monat"))]),
        kachel(g("energie_jahr"), "Jahr", 6, sichtbar=[da(g("energie_jahr"))]),
        kachel(g("kosten_jahr"), "Kosten Jahr", 6, sichtbar=[da(g("kosten_jahr"))]),
        kachel(g("energie_stunde"), "Diese Stunde", 6, sichtbar=[da(g("energie_stunde"))]),
        kachel(g("kosten_stunde"), "Kosten Stunde", 6, sichtbar=[da(g("kosten_stunde"))]),
        kachel(e("sensor", "strompreis_aktuell"), "Strompreis", 6, sichtbar=[da(e("sensor", "strompreis_aktuell"))]),
        kachel(e("number", "strompreis"), "Fester Preis (Ersatz)", 6, sichtbar=[da(e("number", "strompreis"))]),
        markdown(HEIZSTAB_ANTEIL, sichtbar=[da(e("sensor", "heizstab_energie_tag")), da(g("energie_tag"))]),
    ])
    verlauf = abschnitt([
        kopf("Verlauf", "mdi:chart-bar"),
        {
            "type": "statistics-graph",
            "title": "Verbrauch je Tag",
            "entities": [{"entity": S18_VERBRAUCH, "name": "kWh"}],
            "stat_types": ["change"],
            "period": "day",
            "days_to_show": 30,
            "chart_type": "bar",
            "grid_options": {"columns": "full", "rows": 5},
        },
        {
            "type": "statistics-graph",
            "title": "Kosten je Tag",
            "entities": [{"entity": g("kosten"), "name": "€"}],
            "stat_types": ["change"],
            "period": "day",
            "days_to_show": 30,
            "chart_type": "bar",
            "grid_options": {"columns": "full", "rows": 5},
            "visibility": [da(g("kosten"))],
        },
        {
            "type": "statistics-graph",
            "title": "Kosten je Monat",
            "entities": [{"entity": g("kosten"), "name": "€"}],
            "stat_types": ["change"],
            "period": "month",
            "days_to_show": 365,
            "chart_type": "bar",
            "grid_options": {"columns": "full", "rows": 5},
            "visibility": [da(g("kosten"))],
        },
    ])
    je_geraet_karten: list[dict[str, Any]] = [kopf("Je Gerät", "mdi:power-socket-de")]
    for key, name in GERAETE.items():
        je_geraet_karten += [
            kachel(e("sensor", f"{key}_energie_tag"), f"{name} heute", 6, sichtbar=[da(e("sensor", f"{key}_energie_tag"))],
                   inhalt=["state"]),
            kachel(e("sensor", f"{key}_kosten_monat"), f"{name} Monat", 6, sichtbar=[da(e("sensor", f"{key}_kosten_monat"))]),
            kachel(e("sensor", f"{key}_laufzeit_tag"), f"{name} Laufzeit heute", 6,
                   sichtbar=[da(e("sensor", f"{key}_laufzeit_tag"))]),
            kachel(e("sensor", f"{key}_leistung"), f"{name} Leistung", 6, sichtbar=[da(e("sensor", f"{key}_leistung"))]),
        ]
    alle_geraete = [e("sensor", f"{k}_energie_tag") for k in GERAETE]
    je_geraet_karten.append(
        hinweis(
            "Für Werte **je Gerät** bei der Einrichtung je Steckdose einen Stromzähler oder die Nennleistung "
            "(Watt) eintragen – dann rechnet die Automatik Leistung × Einschaltdauer.",
            [fehlt(x) for x in alle_geraete],
        )
    )
    je_geraet = abschnitt(je_geraet_karten)
    herkunft = abschnitt([
        kopf("Stromherkunft", "mdi:solar-power-variant"),
        kachel("sensor.aquarium_anteil_pv", "PV", 4, icon="mdi:solar-power"),
        kachel("sensor.aquarium_strom_aus_pv", "aus PV", 4, icon="mdi:solar-power"),
        kachel("sensor.aquarium_anteil_akku", "Akku", 4, icon="mdi:home-battery"),
        kachel("sensor.aquarium_strom_aus_akku", "aus Akku", 4, icon="mdi:home-battery"),
        kachel("sensor.aquarium_anteil_netz", "Netz", 4, icon="mdi:transmission-tower"),
        kachel("sensor.aquarium_strom_aus_netz", "aus Netz", 4, icon="mdi:transmission-tower"),
    ])
    return ansicht("Strom & Kosten", "strom", "mdi:lightning-bolt", [gesamt, verlauf, je_geraet, herkunft])


# ---------------------------------------------------------------------------- Filter und Pumpe

def ansicht_filter() -> dict[str, Any]:
    stoerungen = {
        "communication_error": "Kommunikation",
        "motor_overcurrent": "Überstrom",
        "motor_overvoltage": "Überspannung",
        "motor_undervoltage": "Unterspannung",
        "motor_stall": "Motor blockiert",
        "no_load": "Leerlauf",
        "over_temperature": "Übertemperatur",
    }
    pumpe = abschnitt([
        kopf("Filterpumpe", "mdi:pump", [alarm_badge(e("binary_sensor", "filterpumpe_stoerung"), "Störung")]),
        kachel(PUMPE, "Pumpe", 6),
        kachel(e("binary_sensor", "filterpumpe_stoerung"), "Störung", 6),
        kachel(f"number.{JEBAO}_motor_speed", "Drehzahl", "full", features=[{"type": "numeric-input", "style": "buttons"}]),
        kachel(FUTTER, "Futterpause", 6, icon="mdi:food-drumstick", sichtbar=[da(FUTTER)]),
        zahl(e("number", "futterpause_dauer"), "Dauer", 6, sichtbar=[da(e("number", "futterpause_dauer"))]),
        {
            "type": "history-graph",
            "title": "Pumpe (48 h)",
            "hours_to_show": 48,
            "entities": [{"entity": PUMPE, "name": "Pumpe"}, {"entity": f"number.{JEBAO}_motor_speed", "name": "Drehzahl"}],
            "grid_options": {"columns": "full", "rows": 4},
        },
    ])
    melder = abschnitt(
        [kopf("Störmelder der Pumpe", "mdi:alert-circle-outline", stil="subtitle")]
        + [kachel(f"binary_sensor.{JEBAO}_{k}", n, 6) for k, n in stoerungen.items()]
    )
    filter_ = abschnitt([
        kopf("Filterreinigung", "mdi:air-filter", [alarm_badge(e("binary_sensor", "filterreinigung_faellig"), "fällig", "amber")]),
        kachel(FILTER, "Nächste Reinigung", "full", icon="mdi:air-filter"),
        kachel(e("sensor", "filterreinigung_naechste"), "Datum", 6),
        kachel(e("sensor", "filterreinigung_in_tagen"), "In Tagen", 6),
        kachel(e("date", "filter_zuletzt_gereinigt"), "Zuletzt gereinigt", "full", features=[{"type": "date-set"}],
               sichtbar=[da(e("date", "filter_zuletzt_gereinigt"))]),
        *[
            kachel(e("date", f"filtermatte_{n}_gereinigt"), f"Matte {n} gereinigt", 6, features=[{"type": "date-set"}],
                   sichtbar=[da(e("date", f"filtermatte_{n}_gereinigt"))])
            for n in range(1, 13)
        ],
        zahl(e("number", "filter_intervall"), "Reinigungszyklus (Tage)", sichtbar=[da(e("number", "filter_intervall"))]),
        zahl(e("number", "filter_intervall_monate"), "Reinigungszyklus (Monate)",
             sichtbar=[da(e("number", "filter_intervall_monate"))]),
        taste(e("button", "filter_gereinigt"), "Heute gereinigt",
              "Reinigung als heute erledigt eintragen? Bei mehreren Matten gilt das für die nächste Matte.",
              "full", icon="mdi:check-circle-outline"),
    ])
    return ansicht("Filter & Pumpe", "filter", "mdi:pump", [pumpe, filter_, melder])


# ---------------------------------------------------------------------------- Licht und CO2

def ansicht_licht_co2() -> dict[str, Any]:
    tagesablauf = abschnitt([
        kopf("Tagesablauf", "mdi:timeline-clock-outline"),
        markdown(TAGESABLAUF),
    ], sichtbar=[irgendeins(LICHT_PLAN, CO2_PLAN)])
    co2 = abschnitt([
        kopf("CO2", "mdi:molecule-co2", [alarm_badge(e("binary_sensor", "ph_alarm"), "pH")]),
        kachel(CO2, "CO2", 6),
        kachel(CO2_AUTOMATIK, "Automatik", 6, icon="mdi:robot"),
        kachel(CO2_PLAN, "Plan heute", "full", icon="mdi:calendar-clock"),
        plan_karte("Eigener CO2-Plan", [(e("text", "co2_plan_werktag"), "Werktag"),
                                        (e("text", "co2_plan_wochenende"), "Wochenende")]),
        zahl(e("number", "co2_vorlauf"), "An vor Licht an", sichtbar=[da(e("number", "co2_vorlauf"))]),
        zahl(e("number", "co2_frueher_aus"), "Aus vor Licht aus", sichtbar=[da(e("number", "co2_frueher_aus"))]),
        zahl(e("number", "ph_ziel"), "pH-Ziel", sichtbar=[da(e("number", "ph_ziel"))]),
        zahl(e("number", "ph_hysterese"), "pH-Hysterese", sichtbar=[da(e("number", "ph_hysterese"))]),
        zahl(e("number", "ph_alarm_unter"), "pH-Alarm unter", sichtbar=[da(e("number", "ph_alarm_unter"))]),
        {
            "type": "history-graph",
            "title": "CO2 (48 h)",
            "hours_to_show": 48,
            "entities": [{"entity": CO2, "name": "CO2"}],
            "grid_options": {"columns": "full", "rows": 3},
        },
        hinweis(
            "**Umstellen:** Zuerst deine bisherige Automation *Aqua CO2 Zeitschaltung* ausschalten, dann hier "
            "*Automatik* einschalten – sonst schalten beide.",
            [{"condition": "state", "entity": e("switch", "co2_automatik"), "state": "off"},
             {"condition": "state", "entity": "automation.aquarium_co2_zeitplan", "state": "on"}],
        ),
    ])
    licht_da = LICHT_AUTOMATIK
    plan_wt = e("text", "lichtplan_werktag")

    def n(key: str, name: str, stil: str = "buttons") -> dict[str, Any]:
        return zahl(e("number", key), name, 12, stil, sichtbar=[da(e("number", key))])

    licht = abschnitt([
        kopf("Beleuchtung", "mdi:lightbulb-on-outline"),
        kachel(LICHT, "Licht (von Hand)", 6, sichtbar=[da(LICHT)]),
        kachel(licht_da, "Automatik", 6, icon="mdi:robot", sichtbar=[da(licht_da)]),
        kachel(LICHT_PLAN, "Plan heute", "full", icon="mdi:calendar-clock", sichtbar=[da(LICHT_PLAN)]),
        plan_karte("Lichtplan", [(plan_wt, "Werktag"), (e("text", "lichtplan_wochenende"), "Wochenende")]),
        markdown(PLAN_HILFE, sichtbar=[da(plan_wt)]),
        kachel(e("sensor", "licht_dauer"), "Lichtdauer laut Plan", 6, icon="mdi:sun-clock-outline",
               sichtbar=[da(e("sensor", "licht_dauer"))]),
        kachel(e("sensor", "beleuchtungsdauer_tag"), "Heute an", 6, icon="mdi:lightbulb-on-outline",
               sichtbar=[da(e("sensor", "beleuchtungsdauer_tag"))]),
        kachel(e("sensor", "licht_helligkeit_soll"), "Helligkeit soll", "full", sichtbar=[an(licht_da)]),
        # Gemeinsame Helligkeit – solange alle Lampen gleich hell sind (oder es nur eine Lampe gibt)
        zahl(e("number", "licht_helligkeit"), "Helligkeit laut Plan", 12, "slider", sichtbar=[
            da(e("number", "licht_helligkeit")),
            {"condition": "or", "conditions": [an(LICHT_GLEICH), fehlt(LICHT_GLEICH)]},
        ]),
        kachel(LICHT_GLEICH, "Alle Lampen gleich hell", "full", icon="mdi:lightbulb-group", sichtbar=[da(LICHT_GLEICH)]),
        # Eigene Helligkeit je Sunriser-Kanal, wenn nicht alle gleich hell sind
        *[
            zahl(e("number", f"licht_helligkeit_kanal_{k}"), f"Kanal {k}", 6, "slider",
                 sichtbar=[da(e("number", f"licht_helligkeit_kanal_{k}")), aus(LICHT_GLEICH)])
            for k in range(1, 11)
        ],
        n("licht_hand_helligkeit", "Helligkeit von Hand", "slider"),
        n("licht_hand_dauer", "Von Hand: zurück zum Plan nach"),
        n("licht_sonnenaufgang", "Sonnenaufgang (Dauer)"),
        n("licht_sonnenuntergang", "Sonnenuntergang (Dauer)"),
        n("licht_dimmzeit", "Dimmzeit bei Pausen"),
        markdown(LICHT_HINWEIS, sichtbar=[da(licht_da)]),
    ], sichtbar=[irgendeins(licht_da, plan_wt)])
    dauer_tag = e("sensor", "beleuchtungsdauer_tag")
    beleuchtungsdauer = abschnitt([
        kopf("Beleuchtungsdauer", "mdi:sun-clock"),
        kachel(dauer_tag, "Heute", 6, icon="mdi:lightbulb-on-outline"),
        kachel(e("sensor", "beleuchtungsdauer_woche"), "Diese Woche", 6, icon="mdi:calendar-week"),
        kachel(e("sensor", "beleuchtungsdauer_monat"), "Dieser Monat", 6, icon="mdi:calendar-month"),
        kachel(e("sensor", "beleuchtungsdauer_jahr"), "Dieses Jahr", 6, icon="mdi:calendar-blank"),
        markdown(BELEUCHTUNGSDAUER),
    ], sichtbar=[da(dauer_tag)])
    licht_hinweis = abschnitt([
        kopf("Beleuchtung", "mdi:lightbulb-on-outline"),
        hinweis(
            "Die Lichtplanung ist noch nicht eingerichtet – der Sunriser schaltet mit seiner eigenen Zeitschaltung. "
            "Wenn du willst, richtest du sie unter *Konfigurieren → Beleuchtung* ein (Werktag/Wochenende, "
            "beliebig viele Zeiten, Helligkeit, Sonnenauf- und -untergang).",
            [fehlt(licht_da), fehlt(plan_wt)],
        ),
    ], sichtbar=[fehlt(licht_da), fehlt(plan_wt)])
    return ansicht("Licht & CO2", "licht-co2", "mdi:molecule-co2", [tagesablauf, licht, beleuchtungsdauer, co2, licht_hinweis])


# ---------------------------------------------------------------------------- Pflege

def ansicht_pflege() -> dict[str, Any]:
    auswahl = e("select", "wasserwechsel_eintrag")
    plan = abschnitt([
        kopf("Pflegeplan", "mdi:calendar-check"),
        markdown(PFLEGEPLAN),
    ])
    wasserwechsel = abschnitt([
        kopf("Wasserwechsel", "mdi:water-sync"),
        kachel(WW_LETZTER, "Letzter", 6, icon="mdi:calendar"),
        kachel(WW_TAGE, "Vor", 6, icon="mdi:timer-sand"),
        kachel(e("sensor", "wasserwechsel_30_tage"), "Letzte 30 Tage", 6, icon="mdi:water-percent"),
        kachel(e("sensor", "wasserwechsel_naechster"), "Nächster", 6, icon="mdi:calendar-arrow-right"),
        zahl(e("number", "wasserwechsel_intervall"), "Erinnern alle (0 = aus)",
             sichtbar=[da(e("number", "wasserwechsel_intervall"))]),
    ], sichtbar=[da(WW_LETZTER)])
    formular = abschnitt([
        kopf("Eintragen oder ändern", "mdi:pencil"),
        kachel(auswahl, "Eintrag", "full", icon="mdi:format-list-bulleted", features=[{"type": "select-options"}]),
        kachel(e("date", "wasserwechsel_datum"), "Datum", "full", features=[{"type": "date-set"}]),
        zahl(e("number", "wasserwechsel_prozent"), "Menge"),
        taste(e("button", "wasserwechsel_speichern"), "Speichern", None, 6, icon="mdi:content-save"),
        taste(e("button", "wasserwechsel_loeschen"), "Löschen", "Den gewählten Wasserwechsel löschen?", 6,
              icon="mdi:delete-outline"),
        markdown(
            "<small>**Neu:** *Neuer Wasserwechsel* wählen, Datum und Menge einstellen, *Speichern*. "
            "**Ändern:** den Eintrag wählen, Werte anpassen, *Speichern* – oder *Löschen*.</small>"
        ),
    ], sichtbar=[da(auswahl)])
    liste = abschnitt([
        kopf("Verlauf", "mdi:history"),
        markdown(WASSERWECHSEL_LISTE),
    ], sichtbar=[da(WW_LETZTER)])
    return ansicht("Pflege", "pflege", "mdi:calendar-check", [plan, formular, wasserwechsel, liste])


# ---------------------------------------------------------------------------- Wasser und Dünger

def ansicht_wasser() -> dict[str, Any]:
    nf_da = e("switch", "nachfuellautomatik")
    leck_da = e("binary_sensor", "leckage")
    nachfuellen = abschnitt([
        kopf("Nachfüllautomatik", "mdi:water-plus", [
            alarm_badge(e("binary_sensor", "nachfuellen_gesperrt"), "gesperrt"),
            alarm_badge(e("binary_sensor", "wasserstand_niedrig"), "niedrig", "amber"),
        ]),
        kachel(e("sensor", "nachfuellen_status"), "Status", "full"),
        kachel(nf_da, "Automatik", 6, icon="mdi:robot"),
        kachel(e("binary_sensor", "nachfuellen_laeuft"), "Pumpe läuft", 6),
        kachel(e("binary_sensor", "wasserstand_niedrig"), "Wasserstand niedrig", 6),
        kachel(e("binary_sensor", "nachfuellen_gesperrt"), "Gesperrt", 6),
        kachel(e("sensor", "nachfuellen_heute"), "Heute", 6),
        kachel(e("sensor", "nachfuellen_laeufe_heute"), "Läufe heute", 6),
        kachel(e("sensor", "nachfuellen_letzte"), "Zuletzt", 6),
        kachel(e("sensor", "nachfuellen_gesamt"), "Gesamt", 6),
        kachel(e("sensor", "nachfuellen_vorrat"), "Vorrat", 6, sichtbar=[da(e("sensor", "nachfuellen_vorrat"))]),
        taste(e("button", "nachfuellen_jetzt"), "Jetzt nachfüllen", "Jetzt einmal nachfüllen?", icon="mdi:water-pump"),
        taste(e("button", "nachfuellen_entsperren"), "Entsperren", "Nachfüllautomatik entsperren? Vorher die Ursache prüfen!",
              icon="mdi:lock-open-variant"),
        taste(e("button", "nachfuellen_vorrat_aufgefuellt"), "Vorrat aufgefüllt", "Vorratsbehälter als voll eintragen?",
              icon="mdi:cup-water", sichtbar=[da(e("button", "nachfuellen_vorrat_aufgefuellt"))]),
    ], sichtbar=[da(nf_da)])
    leckage = abschnitt([
        kopf("Leckage", "mdi:water-alert", [alarm_badge(leck_da, "Leck!")]),
        kachel(leck_da, "Leckagemelder", "full"),
        taste(e("button", "leckage_quittieren"), "Leckage quittieren", "Leck beseitigt? Alarm quittieren und Geräte freigeben?",
              "full", icon="mdi:check-decagram"),
    ], sichtbar=[da(leck_da)])

    duenger_karten: list[dict[str, Any]] = [kopf("Dünger", "mdi:bottle-tonic-plus")]
    kennungen = []
    for n in (1, 2, 3, 4):
        k = lambda f, d="sensor", n=n: e(d, f"duenger_{n}_{f}")  # noqa: E731
        kennungen += [k("fuellstand"), k("rest"), k("heute")]
        duenger_karten += [
            {**kopf(f"Kanal {n}", "mdi:numeric-%d-circle-outline" % n, [alarm_badge(k("nachfuellen", "binary_sensor"), "nachfüllen", "amber")],
                    "subtitle"), "visibility": [irgendeins(k("fuellstand"), k("rest"), k("heute"))]},
            kachel(k("fuellstand"), "Füllstand", "full", features=[{"type": "bar-gauge", "min": 0, "max": 100}],
                   sichtbar=[da(k("fuellstand"))]),
            kachel(k("rest"), "Rest", 6, sichtbar=[da(k("rest"))]),
            kachel(k("reicht_noch"), "Reicht noch", 6, sichtbar=[da(k("reicht_noch"))]),
            kachel(k("heute"), "Heute dosiert", 6, sichtbar=[da(k("heute"))]),
            kachel(k("letzte_dosierung"), "Zuletzt", 6, sichtbar=[da(k("letzte_dosierung"))]),
            taste(k("aufgefuellt", "button"), "Aufgefüllt", "Behälter als voll eintragen?", "full", icon="mdi:refresh",
                  sichtbar=[da(k("aufgefuellt", "button"))]),
            {
                "type": "statistics-graph",
                "title": "Dosiert je Tag",
                "entities": [{"entity": k("gesamt"), "name": "ml"}],
                "stat_types": ["change"],
                "period": "day",
                "days_to_show": 14,
                "chart_type": "bar",
                "grid_options": {"columns": "full", "rows": 4},
                "visibility": [da(k("gesamt"))],
            },
        ]
    duenger = abschnitt(duenger_karten, sichtbar=[irgendeins(*kennungen)])

    nichts = [fehlt(nf_da), fehlt(leck_da)] + [fehlt(x) for x in kennungen]
    leer = abschnitt([
        kopf("Wasser & Dünger", "mdi:water-plus"),
        {  # der Abschnitt ist nur ohne diese Teile sichtbar
            "type": "markdown",
            "content": "Hier erscheinen **Nachfüllautomatik**, **Leckagemelder** und **Dünger**, sobald du sie unter "
            "*Einstellungen → Geräte & Dienste → peBs Aquarium-Automatik → Konfigurieren* einrichtest.",
            "grid_options": {"columns": "full"},
        },
    ], sichtbar=nichts)
    return ansicht("Wasser & Dünger", "wasser", "mdi:water-plus", [nachfuellen, leckage, duenger, leer])


# ---------------------------------------------------------------------------- System

def ansicht_system() -> dict[str, Any]:
    nicht = e("binary_sensor", "nicht_erreichbar")
    erreichbarkeit = abschnitt([
        kopf("Erreichbarkeit", "mdi:lan-check", [alarm_badge(nicht, "offline", "orange")]),
        kachel(nicht, "Geräte nicht erreichbar", "full"),
        kachel(e("sensor", "ausfaelle_heute"), "Ausfälle heute", 6, icon="mdi:counter"),
        kachel(e("sensor", "ausfaelle_gesamt"), "Ausfälle gesamt", 6, icon="mdi:counter"),
        kachel(e("sensor", "ausfalldauer_heute"), "Dauer heute", 6),
        kachel(e("sensor", "ausfalldauer_gesamt"), "Dauer gesamt", 6),
        {
            "type": "markdown",
            "grid_options": {"columns": "full"},
            "content": (
                DATUMSFORMAT
                + "{% set s = 'sensor.aquarium_letzter_ausfall' %}"
                "{% if states(s) not in ['unknown', 'unavailable'] %}"
                "**Letzter Ausfall:** {{ state_attr(s, 'name') }} am "
                "{{ as_timestamp(states(s)) | timestamp_custom(dk ~ ' um %H:%M') }}, "
                "Dauer {{ state_attr(s, 'dauer') }}{{ ' (läuft noch)' if state_attr(s, 'laeuft_noch') }}  \n"
                "_{{ state_attr(s, 'diagnose') or '' }}_"
                "{% else %}Bisher kein Ausfall erfasst.{% endif %}\n\n"
                "| Gerät | | heute | gesamt | zuletzt |\n|:--|:-:|--:|--:|:--|\n"
                "{% for d in (state_attr('sensor.aquarium_ausfaelle_heute', 'geraete') or []) | sort(attribute='name') %}"
                "| {{ d.name }} | {{ '✅' if d.erreichbar else '❌' }} | {{ d.heute }} | {{ d.gesamt }} | "
                "{{ d.letzte_dauer if d.letzter_beginn else '–' }} |\n{% endfor %}"
            ),
        },
    ], spalten=2)
    wartung = abschnitt([
        kopf("Wartung", "mdi:wrench"),
        kachel(WARTUNG, "Wartung (Wasserwechsel)", "full", icon="mdi:wrench"),
        zahl(e("number", "wartung_dauer"), "Dauer"),
        {
            "type": "logbook",
            "title": "Protokoll",
            "hours_to_show": 72,
            "target": {"entity_id": [STATUS, e("sensor", "letzter_ausfall"), WARTUNG, PUMPE, CO2, LICHT,
                                     CO2_AUTOMATIK, LICHT_AUTOMATIK]},
            "grid_options": {"columns": "full", "rows": 8},
        },
    ])
    einstellungen = abschnitt([
        kopf("Einstellungen", "mdi:cog"),
        verknuepfung("Aquarium-Automatik öffnen", INTEGRATION, "mdi:cog",
                     "Geräte, Sensoren, Filter, CO2 und Licht einstellen", "full"),
        markdown(
            "<small>Dort auf **Konfigurieren** tippen. Pläne, Temperaturen und Zeiten stellst du direkt "
            "hier im Dashboard ein.</small>"
        ),
    ])
    return ansicht("System", "system", "mdi:lan-check", [erreichbarkeit, wartung, einstellungen])


def alle_ansichten() -> list[dict[str, Any]]:
    return [
        ansicht_temperatur(), ansicht_strom(), ansicht_filter(), ansicht_licht_co2(), ansicht_pflege(), ansicht_wasser(),
        ansicht_system(),
    ]


def main() -> None:
    ansichten = alle_ansichten()
    patch = [
        {"op": "add", "path": "/views/0/title", "value": "Übersicht"},
        {"op": "add", "path": "/views/0/sections/0", "value": uebersicht_abschnitt()},
    ] + [{"op": "add", "path": "/views/-", "value": a} for a in ansichten]
    ordner = Path(__file__).parent
    (ordner / "dashboard_patch.json").write_text(json.dumps(patch, ensure_ascii=False, separators=(",", ":")))
    (ordner / "dashboard_ansichten.json").write_text(
        json.dumps({"uebersicht_abschnitt": uebersicht_abschnitt(), "ansichten": ansichten}, ensure_ascii=False, indent=1)
    )
    print(f"{len(patch)} Patch-Schritte, {len(json.dumps(patch, ensure_ascii=False, separators=(',', ':')))} Zeichen")


if __name__ == "__main__":
    main()
