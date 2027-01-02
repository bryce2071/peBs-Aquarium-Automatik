# Hinweise für Claude

## Überblick

Domain `pebs_aquarium`. Keine eigene Karte: Das Dashboard besteht aus Standardkarten und wird mit
`werkzeuge/dashboard_erzeugen.py` erzeugt.

- Heizstab und Kühlung regeln, Messwerte prüfen, bei Sensorausfall sicher abschalten.
- Licht und CO2 nach Plan (auch über den Tagesplaner eines Sunriser), Strom und Kosten je Gerät.
- Filterpumpe, Fütterungspause, Filterpflege, Wasserwechsel, Dünger, Nachfüllautomatik, Leckage, Geräteausfälle.

- Achtung: Beim Nutzer sind die Textkarten mit Vorlagen seit dem 2.1.2027 durch eigene Karten mit Feldern ersetzt
  (`custom:pebs-aqua-…`, `www/peBs-aquarium-karten/` in Home Assistant, README dort). `dashboard_erzeugen.py` erzeugt noch die alten
  Karten – sein Dashboard nicht damit überschreiben. Ändern sich Attribute der Sensoren, die Karten mitziehen.

Aufbau: Je Aufgabe ein Baustein `b_*.py` (Home-Assistant-Teil), die Rechenlogik dazu ohne Home Assistant in einem
eigenen Modul. `steuerung.py` verbindet alle Bausteine.

## Thema → Datei

Zuerst hier nachsehen und nur die genannten Dateien öffnen. Pfade unter `custom_components/pebs_aquarium/`. „Einstieg“ sind Klassen und Funktionen
zum Suchen mit `grep`. Kommt eine Funktion dazu oder zieht sie um, Überblick und Tabelle mitpflegen.

| Thema | Dateien | Einstieg |
| --- | --- | --- |
| Zentrale, Laden, Speichern, Takt | `steuerung.py` | `AquariumSteuerung`, `Baustein`, `async_laden` |
| Temperatur, Heizstab, Kühlung | `b_temperatur.py`, `temperatur.py` | `TemperaturBaustein`, `Temperaturfilter`, `entscheiden` |
| Licht, CO2, pH | `b_licht.py`, `zeitplan.py` | `LichtBaustein`, `plan_lesen`, `helligkeit`, `co2_nach_ph` |
| Sunriser-Lampen | `sunriser.py` | `kanaele`, `kurven_text` |
| Beleuchtungsdauer | `dauer.py` | `Dauerzaehler` |
| Strom und Kosten | `b_energie.py`, `energie.py` | `EnergieBaustein`, `Zaehlwerk`, `Integrator` |
| Filterpumpe, Fütterungspause, Filterreinigung | `b_pumpe.py`, `pflege.py` | `PumpenBaustein`, `naechste_reinigung` |
| Nachfüllautomatik, Leckage | `b_nachfuellen.py`, `nachfuellen.py` | `NachfuellBaustein`, `Nachfuellautomatik` |
| Dünger | `b_duenger.py`, `pflege.py` | `DuengerBaustein`, `reichweite_tage` |
| Wasserwechsel | `b_wasserwechsel.py` | `WasserwechselBaustein` |
| Geräteausfälle und Ursache | `b_erreichbarkeit.py`, `erreichbarkeit.py` | `ErreichbarkeitsBaustein`, `diagnose_saetze` |
| Entitäten | `sensor.py`, `binary_sensor.py`, `switch.py`, `button.py`, `number.py`, `select.py`, `date.py`, `text.py` | `AquariumSensor`, `AquariumSchalter`, `PlanText` |
| Zuordnung der Entitäten zu Untergeräten | `bereiche.py` | `bereich_fuer` |
| Meldungen und Protokolltexte | `texte.py` | `text` |
| Einrichtung | `config_flow.py` | `schema_temperatur`, `schema_beleuchtung`, `pruefen` |
| Namen, Übersetzungen, Symbole | `werkzeuge/texte_erzeugen.py` | `_entitaeten`, `uebersetzung` |
| Dashboard | `werkzeuge/dashboard_erzeugen.py` | `alle_ansichten` |

`translations/*.json` und `icons.json` nicht von Hand ändern, sondern `werkzeuge/texte_erzeugen.py` anpassen und `python werkzeuge/texte_erzeugen.py` ausführen – die Tests prüfen das.

Tests: `python -m pytest -q tests`.

## Versionsnummern und Releases

- Umbenannt am 28.12.2026: Das Repo hieß bis dahin `peBs-Aquarium-Automatik`. GitHub leitet alte Adressen weiter; der Marketplace
  behält in Home Assistant Ordner, Domain und Karten-Adresse unverändert – dort heißt also nichts neu.
- Jede Änderung an `custom_components/` bekommt eine neue Versionsnummer `x.y.z`: Fehlerbehebung → z, neue Funktion → y, große Umstellung → x.
- Die Nummer steht an diesen Stellen und muss überall gleich sein:
  - `custom_components/pebs_aquarium/manifest.json` („version“)
  - `custom_components/pebs_aquarium/const.py` (`VERSION`)
- Nach dem Push auf `main` legt die Action „Release“ (`.github/workflows/release.yml`) Tag und GitHub-Release mit dieser Nummer an (ohne „v“, z. B. `1.4.0`). Die Commit-Texte seit dem letzten Release werden zu den Release-Notes, die Home Assistant im Update-Dialog zeigt – deshalb als Betreff „x.y.z: Was ist neu“ und darunter kurz auf Deutsch, was sich ändert.
- Ohne neue Nummer gibt es kein Release, und der Marketplace in Home Assistant bietet kein Update an; die Action schlägt dann fehl. Tags und Releases nicht von Hand anlegen oder verschieben.
- In Home Assistant installieren: warten, bis GitHub das Release in der Liste zeigt (`gh api repos/bryce2071/peBs-ha-aquarium-automation/releases --jq '.[0].tag_name'` ergibt `x.y.z`; das dauert manchmal einige Minuten, vorher sieht es der Marketplace nicht), dann im Marketplace `update_information` und `download` für dieses Repo, danach Home Assistant neu starten.

## Dubletten (Regel für alle peBs-Integrationen, festgelegt am 27.12.2026)

- Wunsch des Nutzers: Vor jedem automatischen Anlegen oder Übernehmen prüfen, ob es das schon gibt.
  - Sicher doppelt: das neue Exemplar von selbst weg, das ältere bleibt mit allem, was daran hängt. Nur eine Meldung
    „… war eine Dublette“ – keine Aufgabe, zählt nirgends mit –, mit „Zurückholen“, wo es geht.
  - Unsicher: eine Frage „Ist das doppelt?“ mit Ja und Nein und beiden Dokumenten bzw. Einträgen direkt darunter
    (nebeneinander, am Handy untereinander). Nur dann eine Aufgabe.
  - Anderes Datum, anderer Betrag, andere Nummer oder eine andere Person im Haushalt: kein Doppel, keine Frage.
- Dokumente (Paperless, Synology Drive) prüft und löscht nur peBs Assistent; hier geht es um die eigenen Einträge.
  Vorbild: Repo peBs-ha-assistent, `dubletten_logik.py`, `dubletten.py`, in der Karte `_dublettenHtml` und
  `_dubletteFrageHtml` (dort in der CLAUDE.md: „Dubletten ab“).
- Diese Regel ist hier nur festgehalten. Was es in dieser Integration schon gegen Doppeltes gibt, steht oben; bei der
  nächsten passenden Änderung angleichen. Verlangt eine Regel oben ausdrücklich ein OK vor dem Löschen, vorher fragen.

## Veröffentlichung: Lizenz, Haftungsausschluss, keine echten Daten

Das Repo ist öffentlich. Seit 6.12.2026 gilt (so für alle peBs-Repos festgelegt):

- Lizenz MIT (Datei `LICENSE`). Die README endet mit dem Abschnitt „Haftungsausschluss“ (privates Hobbyprojekt,
  kostenlos und ohne Gewähr, Nutzung auf eigene Gefahr, darunter eine englische Zeile) – beim Überarbeiten der
  README stehen lassen.
- Tests, Beispiele und Kommentare nur mit erfundenen Namen und Orten (z. B. „Musterstadt“): keine echten Namen,
  Adressen, Koordinaten, Kennzeichen, Vertrags- oder Versichertennummern, Zugangsdaten oder Messwerte.
