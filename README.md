# peBs Aquarium-Automatik

[![Prüfen](https://github.com/bryce2071/peBs-ha-aquarium-automation/actions/workflows/validate.yml/badge.svg)](https://github.com/bryce2071/peBs-ha-aquarium-automation/actions/workflows/validate.yml)

Home-Assistant-Integration für das Aquarium: regelt **Heizstab und Kühlung**, ohne dass sie sich in die Quere kommen, prüft die Wassertemperatur auf Plausibilität, schaltet bei einem **Sensorausfall sicher ab**, zählt **Strom und Kosten** je Gerät, plant **Licht und CO2**, überwacht **Filterpumpe, Filterreinigung, Dünger, Nachfüllung, Leckagen** und die **Erreichbarkeit** aller beteiligten Geräte.

*English: aquarium controller for Home Assistant – heater/cooling control with safety fallback, energy and cost tracking, light and CO2 schedules, filter, fertilizer, auto top-off, leak and availability monitoring. UI in German and English.*

## Funktionen

**Temperatur und Sicherheit**
- Heizstab und Kühllüfter an schaltbaren Steckdosen, je Gerät *Automatik / Ein / Aus*.
- Mindest- und Höchsttemperatur im Dashboard einstellbar, mit Hysterese, Totzone (0,5 K) und **Wechselsperre** – Heizstab und Kühlung laufen **nie gleichzeitig**, und nach dem Heizen wird nicht sofort gekühlt (und umgekehrt).
- **Plausibilitätsprüfung**: Werte außerhalb eines Bereichs (Standard 10–35 °C) werden verworfen; plötzliche Sprünge (z. B. 24 → 17 °C) werden ignoriert, ein neuer Wert angefordert und erst übernommen, wenn ein zweiter Messwert sie bestätigt oder sie 10 Minuten bestehen.
- Optional **zweiter Wassertemperatur-Sensor** (Gegenprobe und Ersatz) und **Raumtemperatur** als Plausibilitätscheck.
- **Fallback bei Sensorausfall**: Liefert kein Sensor einen gültigen Wert (Standard 3 Minuten), werden Heizstab und Kühlung ausgeschaltet – mit Eintrag im Protokoll und im Logbuch und einer Benachrichtigung.
- **Temperaturalarm** unter Minimum bzw. über Maximum (Abstand einstellbar).
- Mit **Litern und Heizstab-Watt**: Aufheizprognose („Ziel erreicht ca. 20:45“), gelernte Aufheizrate und Warnung, wenn der Heizstab läuft, die Temperatur aber nicht steigt.
- **Abkühlrate**: in Ruhephasen gelernt (mit Raumtemperatur nach dem Newtonschen Abkühlungsgesetz) und Prognose, wann die Mindesttemperatur erreicht ist; mit Lüfter auch die Kühlrate.
- **Wartung (Wasserwechsel)**: Heizstab und Kühlung (optional auch die Filterpumpe) für eine einstellbare Zeit aus, danach automatisch zurück.

**Strom und Kosten**
- Je Gerät (Heizstab, Kühlung, Beleuchtung, Filterpumpe, CO2) ein Energiezähler (kWh) oder Leistungssensor (W) – oder ohne Zähler Nennleistung × Einschaltdauer.
- Energie und Kosten je **Stunde, Tag, Monat, Jahr** und gesamt, je Gerät und als Summe; Laufzeit heute.
- Optional ein **Zähler für das ganze Aquarium** (z. B. die Messsteckdose, an der alles hängt): Dann ist „Gesamt“ die echte Messung statt der Summe der Geräte.
- Strompreis fest (im Dashboard) oder aus einer Entität (€/kWh oder ct/kWh) – bei der Einrichtung wird der Preis aus dem Energie-Dashboard vorgeschlagen.

**Licht und CO2**
- **Lichtplan als Text** mit beliebig vielen Ein-/Aus-Zeiten, getrennt für **Werktag und Wochenende** (optional Werktag-Sensor mit Feiertagen): „06:00–13:00, 15:00–23:30“. „SA“/„SU“ stehen für den echten Sonnenauf- und -untergang, z. B. „SA–13:00, 15:00–SU“.
- **Immer gedimmt**: das erste Einschalten mit dem Sonnenaufgang, das letzte Ausschalten mit dem Sonnenuntergang, alle Schaltpunkte dazwischen mit der **Dimmzeit** (Standard 10 min). Ohne Übergangsfunktion der Lampe wird alle 20 s nachgestellt.
- **Eigene Helligkeit je Lampe** (ab zwei dimmbaren Lampen): Mit dem Schalter **„Alle Lampen gleich hell“** gilt die gemeinsame „Helligkeit“ für alle Lampen. Schaltest du ihn aus, hat jede Lampe ihren eigenen Regler („Helligkeit Kanal 1“ … bei SunRiser-Kanälen, sonst mit dem Namen der Lampe) – z. B. vorn 85 %, hinten 80 %. Alle Lampen dimmen im selben Verhältnis; „Helligkeit von Hand“ gilt dann für die hellste Lampe, die anderen folgen im Verhältnis. Die eigenen Werte bleiben gespeichert, auch während alle gleich hell sind.
- **Licht von Hand** jederzeit an und aus – gedimmt, mit eigener **Helligkeit von Hand**; mit Automatik gilt das bis zum nächsten Schaltpunkt, außerhalb der Lichtzeiten höchstens bis „zurück zum Plan nach“ (Standard 60 min).
- **Lichtdauer laut Plan** (mit Werktag und Wochenende) und gemessene **Beleuchtungsdauer** in Stunden – heute, diese Woche, diesen Monat und dieses Jahr, jeweils mit Vorperiode (gestern, letzte Woche …) und Durchschnitt je Tag. Gezählt wird, solange mindestens eine Lampe leuchtet.
- **Lichtplan in den SunRiser übertragen** (optional, für Lampen der Integration [SunRiser](https://github.com/MrInterBugs/ha-sunriser)): Die Integration schreibt die Lichtkurve des Tages – Plan, Helligkeit, Sonnenauf-/-untergang und Dimmzeit – in den **Tagesplaner** jedes Kanals und stellt ihn auf „Tagesplaner“. Der SunRiser dimmt dann selbst, auch wenn Home Assistant einmal nicht läuft. Neu geschrieben wird nur, wenn sich etwas ändert (Plan, Einstellungen, Werktag/Wochenende, Sonnenzeiten) oder jemand den Tagesplaner im SunRiser verstellt hat. **Licht von Hand** und der Leckalarm gehen weiterhin: Dann sendet die Integration die Helligkeit alle 30 s neu, bis wieder der Plan gilt. Schaltest du die Lichtautomatik aus, fährt der SunRiser wieder sein eigenes Programm (die vorherige Betriebsart wird gemerkt, Programme und Wochenplaner bleiben unangetastet).
- **Befehl wiederholen** (optional): Für andere Lampensteuerungen, die eine Helligkeit aus Home Assistant nur kurz übernehmen, schickt die Lichtautomatik sie regelmäßig neu. Ein Befehl, der verloren ging (Lampe kurz nicht erreichbar), wird nachgeholt. Mehrere Lampen bekommen ihre Befehle nacheinander.
- **CO2-Automatik** an die Lichtzeiten gekoppelt (vor jedem Licht an ein, vor jedem Licht aus aus, z. B. 45 und 60 min) oder mit **eigenem Plan** – ebenfalls mit beliebig vielen Zeiten, getrennt von den Lichtzeiten; optional **pH-Regelung** mit Zielwert und **pH-Alarm** (CO2 aus).
- Beide Automatiken starten **ausgeschaltet** – damit nichts mit einer vorhandenen Zeitschaltung kollidiert.

**Filter und Pumpe**
- **Filterung mit**: Außen-, Innen-, Rucksack-, Hamburger Mattenfilter oder **Filterbecken** – beim Filterbecken gibt es keine Fütterungspause (steht die Pumpe, zöge der Überlaufschacht das Futter ab), bei Filterbecken und Mattenfilter läuft der Reinigungszyklus in **Monaten**.
- Filterpumpe (z. B. Jebao) mit **Fütterungspause**, **Warnung, wenn die Pumpe aus ist**, optional automatischem Wiedereinschalten und Meldung von **Pumpenstörungen**.
- **Filterreinigung**: zuletzt gereinigt (Taste oder Datum), Intervall, nächste Reinigung mit „in 2 Wochen und 3 Tagen“, Vorwarnung und Erinnerung per Benachrichtigung. Mehrere **Filtermatten** werden reihum gereinigt: je Matte das letzte Datum, angezeigt wird, welche dran ist.

**Wasserwechsel**
- **Liste** aller Wasserwechsel mit Datum, Prozent und Litern; **Formular** zum Eintragen, Ändern und Löschen (Auswahl, Datum, Menge, Speichern/Löschen); letzter Wasserwechsel, Tage seit, Summe der letzten 30 Tage, optional Erinnerung alle x Tage.

**Dünger, Nachfüllen, Leckage**
- Bis zu vier **Dünger**: Füllstand (vom Sensor der Dosierpumpe oder berechnet), heute dosiert, letzte Dosierung, Reichweite in Tagen, **Nachfüllmeldung**, Logbuch-Eintrag je Dosierung, Daten für Tagesdiagramme.
- **Nachfüllautomatik** mit Wasserstandssensor, optionalem Überlaufschutz, Fördermenge, Höchstmenge und -laufzeit, Pause, Tageshöchstmenge und Vorratsbehälter. Jede Sicherung **sperrt** die Automatik, bis du entsperrst; nach einem Neustart ist die Pumpe immer aus.
- **Leckagemelder**: sofortige Benachrichtigung, Nachfüllautomatik gesperrt, gewählte Geräte aus – bis zum Quittieren.

**Erreichbarkeit**
- Alle beteiligten Geräte werden überwacht. Bei einem Ausfall gibt es einen **Protokolleintrag mit Diagnose** (z. B. „Gerät komplett offline“, „Integration Tuya nicht geladen“, „Bluetooth-Proxy sieht das Gerät nicht“, letzte Signalstärke, Batterie) und nach **5 Minuten** (einstellbar) eine Benachrichtigung – und eine, wenn es wieder geht. Fallen mehrere Entitäten desselben Geräts gleichzeitig aus (z. B. Schalter, Drehzahl und Störmelder der Pumpe), kommt **eine gebündelte Meldung je Gerät** statt einer pro Entität.
- Zähler: Ausfälle heute/gesamt, Ausfalldauer, letzter Ausfall mit Dauer, Tabelle je Gerät.

## Installation

### Über den Marketplace (ab Home Assistant 2026.11) bzw. HACS

1. **Marketplace → Über Link hinzufügen** (bei HACS: ⋮ → Benutzerdefinierte Repositories) und `https://github.com/bryce2071/peBs-ha-aquarium-automation` mit dem Typ **Integration** eintragen.
2. „peBs Aquarium-Automatik“ installieren und Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → peBs Aquarium-Automatik**.

### Von Hand

Den Ordner `custom_components/pebs_aquarium` nach `/config/custom_components/` kopieren und Home Assistant neu starten.

## Einrichtung

Auf der ersten Seite wählst du Namen und **Wassertemperatur-Sensor** (alles andere ist optional). Danach führt ein Menü zu den übrigen Seiten – alle optional und später unter **Konfigurieren** änderbar. Jede Seite ist eine Gruppe und darin in **Steuerung** (was geschaltet wird), **Sensoren** (was gelesen wird) und **Konfiguration** (wie gearbeitet wird) unterteilt:

| Seite | Steuerung | Sensoren | Konfiguration |
|---|---|---|---|
| Temperatur | – | Wassertemperatur, zweiter Sensor, Raumtemperatur | Liter, Wechselsperre, Alarmabstand, Plausibilität, Ausfall |
| Heizen | Steckdose Heizstab | Stromzähler | Nennleistung |
| Kühlen | Steckdose Kühllüfter | Stromzähler | Nennleistung |
| Beleuchtung | Steckdose, dimmbare Lampen | Stromzähler, Werktag-Sensor | Nennleistung, Uhrzeit oder Sonnenstand, Versatz, Lichtplan in den SunRiser übertragen, Befehl wiederholen |
| CO2 | Steckdose Magnetventil | Stromzähler, pH-Sensor | Nennleistung, Zeitplan (am Licht oder eigene Zeiten) |
| Filter & Pumpe | Filterpumpe, Pumpenleistung | Stromzähler, Störungsmelder | Filterart, Nennleistung, Pumpe-aus-Warnung |
| Wartung | – | – | Filtermatten reihum, Pumpe bei Wartung aus, Uhrzeit der Erinnerungen, Vorwarnung |
| Düngung | je Kanal: Name, Restmengen-Sensor, Mengen-Zähler, Behälter, Warnschwelle | | |
| Nachfüllautomatik | Pumpe | Wasserstandssensor(en) | Mengen, Zeiten, Grenzen, Vorrat |
| Leckagemelder | – | Melder | was bei Leckage ausgeht |
| System | – | Zähler des ganzen Aquariums, Strompreis-Entität | Benachrichtigung, Meldefrist für Erreichbarkeit |

### Geräte

Unter dem Gerät des Aquariums legt die Integration je Gruppe ein **Untergerät** an (Temperatur, Heizen, Kühlen, Beleuchtung, CO2, Filter & Pumpe, Wartung, Düngung, Nachfüllen, Leckage). Auf jeder Geräteseite stehen die Entitäten wie gewohnt nach **Steuerelementen**, **Sensoren** und **Konfiguration** geordnet. Am Aquarium selbst bleiben Erreichbarkeit, Strompreis und der Gesamtverbrauch. Neue Untergeräte übernehmen einmalig Raum und Labels des Aquariums.

### Datumsformat

Datumsangaben (nächste Filterreinigung, Wasserwechsel, Auswahlliste, Meldungen, Dashboard-Tabellen) erscheinen im Format aus deinen Einstellungen: Sprache und Datumsformat aus dem Profil des Besitzers, sonst die Sprache von Home Assistant – auf Deutsch z. B. 27.11.2026.

## Dashboard

`werkzeuge/dashboard_ansichten.json` enthält fertige Ansichten (Temperatur, Strom & Kosten, Filter & Pumpe, Licht & CO2, Pflege, Wasser & Dünger, System) und einen Übersichtsabschnitt für ein Abschnitte-Dashboard. Karten für Teile, die du (noch) nicht eingerichtet hast, sind ausgeblendet und erscheinen von selbst, sobald die Entitäten existieren. Die Entitäts-IDs gehen vom Namen „Aquarium“ aus; bei einem anderen Namen `P` in `werkzeuge/dashboard_erzeugen.py` anpassen und das Skript ausführen.

Mit dabei:

- **Tagesablauf** – eine Zeitleiste für Licht und CO2 mit Markierung „jetzt“, darunter die Zeiten, die Dauer und die nächste Schaltung.
- **Beleuchtungsdauer** – Stunden heute, diese Woche, diesen Monat und dieses Jahr mit Vorperiode und Durchschnitt je Tag; in der Übersicht „Licht heute“.
- **Pflege** – Pflegeplan (Filtermatte, Wasserwechsel, Dünger, Nachfüllvorrat mit Fortschrittsbalken), Formular für Wasserwechsel und die Liste mit Abstand, Schnitt und Monatssummen.
- **Abkühlung & Prognose** – Abkühlrate, Wärmebilanz zum Raum und wann ohne Heizung die Mindesttemperatur erreicht wäre.
- **Einstellungen** – ein Knopf, der direkt zur Integration führt (dort *Konfigurieren*).

## So regelt die Integration

Mit den Standardwerten (Minimum 24 °C, Maximum 26 °C, Hysterese je 0,3 K):

- **Heizstab an** unter 24,0 °C, **aus** ab 24,3 °C.
- **Kühlung an** über 26,0 °C, **aus** ab 25,7 °C.
- Dazwischen passiert nichts. Mindest- und Höchsttemperatur lassen sich nur so einstellen, dass zwischen „Heizen aus“ und „Kühlen aus“ mindestens 0,5 K Abstand bleibt.
- Nach dem Heizen wartet die Kühlung die **Wechselsperre** ab (Standard 15 min) und umgekehrt – außer die Temperatur liegt jenseits des Alarmabstands.
- *Ein* von Hand: Der Heizstab geht trotzdem bei Erreichen der Höchsttemperatur aus, die Kühlung bei der Mindesttemperatur. Stellst du beide auf *Ein*, geht das andere Gerät zurück auf *Automatik*.
- Bei **Sensorausfall** gehen Heizstab und Kühlung aus – unabhängig von der Betriebsart.

> **Tipp:** Stelle den eingebauten Thermostat des Heizstabs etwa 1–2 °C über deine Höchsttemperatur. Dann ist er eine zweite, unabhängige Sicherung, falls die Steckdose einmal hängen bleibt.

## Entitäten (Auswahl)

Die Entitäts-IDs beginnen mit dem Namen des Aquariums, z. B. `sensor.aquarium_wassertemperatur`.

| Entität | Bedeutung |
|---|---|
| `sensor.…_wassertemperatur`, `sensor.…_status` | geprüfte Temperatur, Zustand der Regelung (mit Grund) |
| `select.…_heizstab_modus`, `select.…_kuehlung_modus` | Automatik / Ein / Aus |
| `number.…_mindesttemperatur`, `number.…_hoechsttemperatur` | Grenzen |
| `switch.…_wartung`, `switch.…_futterpause` | Wartung, Fütterungspause |
| `binary_sensor.…_sensorstoerung`, `…_temperaturalarm`, `…_heizung_unwirksam` | Probleme |
| `sensor.…_<gerät>_energie_tag`, `…_kosten_monat` … | Energie/Kosten je Stunde, Tag, Monat, Jahr |
| `sensor.…_filterreinigung`, `button.…_filter_gereinigt` | Filterpflege |
| `switch.…_lichtautomatik`, `switch.…_co2_automatik`, `text.…_lichtplan_werktag`, `text.…_co2_plan_werktag` … | Licht und CO2 |
| `sensor.…_licht_dauer`, `sensor.…_beleuchtungsdauer_tag`, `…_woche`, `…_monat`, `…_jahr` | Lichtdauer laut Plan, gemessene Beleuchtungsdauer |
| `select.…_wasserwechsel_eintrag`, `date.…_wasserwechsel_datum`, `number.…_wasserwechsel_prozent`, `button.…_wasserwechsel_speichern` | Wasserwechsel-Formular |
| `sensor.…_duenger_1_fuellstand` … | Dünger |
| `switch.…_nachfuellautomatik`, `binary_sensor.…_leckage` | Nachfüllen, Leckage |
| `sensor.…_ausfaelle_heute`, `sensor.…_letzter_ausfall` | Erreichbarkeit |

## Hinweise

- **Sensoren, die nur bei Änderungen melden** (z. B. Tuya-Cloud): „Messwert veraltet nach“ auf 0 lassen, sonst gilt ein ruhiges Becken als Ausfall.
- **Nachfüllautomatik:** vor dem Einschalten prüfen, welchen Zustand der Wasserstandssensor bei fehlendem Wasser meldet. Höchstlaufzeit knapp wählen.
- Ohne Benachrichtigungsdienst landen alle Meldungen im Logbuch und im Protokoll.

## Entwicklung

Tests laufen ohne Home Assistant mit nachgebauten Schnittstellen:

```bash
pip install pytest
python -m pytest tests -q
```

Texte und Symbole der Oberfläche stehen in `werkzeuge/texte_erzeugen.py`; nach Änderungen `python werkzeuge/texte_erzeugen.py` ausführen.

## Lizenz

MIT – siehe [LICENSE](LICENSE).

## Haftungsausschluss

Privates Hobbyprojekt – kostenlos und ohne Gewähr. Die Nutzung erfolgt auf eigene Gefahr; prüfe Ergebnisse und
Einstellungen selbst, bevor du dich darauf verlässt. Die Integration schaltet Geräte am Aquarium – Temperatur, Licht und
Technik bitte weiterhin selbst im Blick behalten.

*Private hobby project, provided free of charge and without any warranty – use at your own risk.*
