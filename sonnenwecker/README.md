# Sonnenwecker

ESP8266 steuert eine WiZ-Lampe als Sonnenaufgangs-Wecker. Kein Webinterface,
keine Konfiguration zur Laufzeit — Zeitplan und Farbverlauf stehen im Code.

## Konfiguration

Alles in `config.h`:

```cpp
const char* wlan_ssid = "grueffeline_gast";
const char* wlan_pwd = "...";
const char* lampe_ip = "192.168.0.78";

// start_stunde, start_minute, ziel_helligkeit in %, aufgang_minuten, nachlauf_minuten
const Alarm werktags   = {6,  0, 100, 30, 30};
const Alarm wochenende = {7, 30, 100, 30, 15};
```

`werktags` gilt Mo–Fr, `wochenende` für Sa und So. Mit diesen Werten:

| Tage | Beginn | Max. Helligkeit | Nachlauf | Aus |
|---|---|---|---|---|
| Mo–Fr | 6:00 | 6:30 | 30 Min | 7:00 |
| Sa, So | 7:30 | 8:00 | 15 Min | 8:15 |

Die Zielhelligkeit gilt für das Ende des Aufgangs und den Nachlauf.
`ziel_helligkeit` unter 10 wird auf 10 geklemmt, über 100 auf 100.

## Verhalten

- WLAN `grueffeline_gast`. Verbindungsaufbau im `setup()` mit 30 s Timeout,
  danach nicht blockierend: eigener Anstoß nur, wenn das SDK nicht vorankommt,
  mit wachsendem Abstand bis 5 Minuten. `WiFi.persistent(false)`, damit keine
  Zugangsdaten in den Flash-Sektor geschrieben werden.
- NTP-Sync beim Start und danach genau einmal pro Kalendertag um Mitternacht,
  ausgelöst vom Datumswechsel (`pool.ntp.org`, `time.nist.gov`). Kein
  Intervall-Zähler, kein Timer-Überlauf-Thema.
- Zeitzone Europe/Berlin inkl. Sommerzeit über POSIX-TZ-String, gesetzt durch
  `configTime(const char* tz, ...)` — die Alt-API `configTime(int, int, ...)`
  setzt einen festen Offset ohne Sommerzeit und ist hier falsch.
- Erfolgsprüfung des Sync über `sntp_getreachability(0)`, nicht über einen
  Vorher/Nachher-Vergleich von `time()` (das ist eine laufende Uhr).
- Synchronisiert wird nur außerhalb des Weckerfensters, damit der Aufgang nicht
  durch die bis zu 20 s Blockade einfriert.
- Alle 2 Sekunden wird die Zielfarbe berechnet, gesendet nur bei Änderung
  (im Nachlauf zusätzlich einmal pro Minute als Wiederholung).
- Ausschalten wird 4× im Abstand von 3 s gesendet. UDP ist verlustbehaftet;
  ein einzelnes verlorenes Paket bedeutet sonst Dauerlicht bis zum Folgetag.
- Nach jedem Reset wird die Lampe ausgeschaltet, unabhängig vom Zeitpunkt.
- Neustart mitten im Aufgang setzt an der zeitlich passenden Stelle fort.

## millis()-Überlauf

`millis()` läuft nach 49,7 Tagen über. Alle Zeitvergleiche nutzen unsigned
Subtraktion (`jetzt - letzter_x >= intervall`), was bei Überlauf per Definition
das richtige Ergebnis liefert. Es gibt deshalb keinen Reset-Zyklus. Ein
täglicher Neustart wäre aus anderen Gründen denkbar (Heap-Fragmentierung), ist
aber nicht eingebaut: er kostet 30 s WLAN-Timeout und 20 s Sync um Mitternacht
und wäre ein zusätzlicher Fehlerpunkt.

## Farbverlauf

Vier Phasen, linear interpoliert, identisch zu `/mnt/sonnenwecker/wakeup.sh`:

| Fortschritt | Farbe | Helligkeit |
|---|---|---|
| 0–25 % | Dunkelrot (5,0,0) → Sattrot (255,10,0) | 10 % |
| 25–55 % | Rot (255,10,0) → Warmes Orange (255,110,5) | 10 % → 20 % |
| 55–80 % | Orange (255,110,5) → Goldgelb (255,190,60) | 20 % → 65 % |
| 80–100 % | Goldgelb (255,190,60) → Tageslichtweiß (255,240,210) | 65 % → Zielhelligkeit |

Die Prozentangaben der Helligkeit beziehen sich auf die Zielhelligkeit, bei
100 % Ziel also 10 → 20 → 65 → 100.

## WiZ-Protokoll

UDP Port 38899, JSON ohne Auswertung der Antwort:

```
{"method":"setPilot","params":{"state":true,"r":255,"g":190,"b":60,"dimming":65}}
{"method":"setState","params":{"state":false}}
```

IP der Lampe: `192.168.0.78`.

## Bauen und flashen

```
cd sonnenwecker
cp _TEMPLATE.config.h config.h     # WLAN-Passwort in config.h eintragen
pio run                            # bauen
pio run -t upload                  # flashen
pio device monitor                 # Log, 9600 Baud
```

`config.h` und `.pio/` sind per `.gitignore` ausgeschlossen.

## Dateien

- `sonnenwecker.ino` — Ablaufsteuerung und Ausschaltlogik
- `alarm.h` — Datenstruktur eines Alarms
- `zeitplan.h` — Alarmwahl nach Wochentag, Fenster, Phasenbestimmung
- `sonnenaufgang.h` — Farbverlauf
- `lampe.h` — WiZ-UDP-Client
- `zeit.h` — NTP-Sync und lokale Zeit
- `wlan.h` — Verbindungsaufbau und Reconnect
- `config.h` — WLAN-Zugang, Lampen-IP, Alarmzeiten

## Geprüft

- Build: RAM 35,7 %, Flash 27,4 %, keine Warnungen bei `-Wall`.
- Symbolbindung im Objekt: `configTime(const char*, const char*, const char*,
  const char*)` — nicht die Alt-API. TZ-Zeichenkette im Firmware-Image vorhanden.
- Farbverlauf: 1001 Stützstellen gegen eine 1:1-Portierung der Shell-Formeln
  verglichen, keine Abweichung. Helligkeitsstaffelung 10 → 20 → 65 → 100.
- Zeitplan mit den ausgelieferten Werten: Übergänge an allen Fenstergrenzen
  (5:59:59/6:00, 6:29:59/6:30, 6:59:59/7:00, 7:29:59/7:30, 8:14:59/8:15).
- Zeitplan mit abweichender Config geprüft: 5:15 mit 60 Min Aufgang, 10 Min
  Nachlauf, 40 % Ziel; 1 Min Aufgang ohne Nachlauf; Start 23:55 (Tagesgrenze).
  Alle Grenzen korrekt, Zielhelligkeit wirkt.
- Tageszähler für den Sync-Auslöser auf Kollisionen geprüft: benachbarte Tage
  unterscheiden sich immer um 1, Monats- und Jahreswechsel eindeutig.
- Helligkeitsbegrenzung: `ziel_helligkeit` unter 10 wird auf 10 geklemmt.
- TZ-String gegen glibc geprüft: Sommer- und Winterzeit korrekt unterschieden.

Nicht geprüft: Laufzeit auf Hardware, WLAN-Verbindung im Gastnetz, tatsächliche
Erreichbarkeit der Lampe per UDP. Die Fritzbox kann in Gastnetzen die
Kommunikation zwischen WLAN-Clients unterbinden — falls die Lampe nicht
reagiert, ist das die erste zu prüfende Stelle.

## Offen

Alarme, deren Fenster über Mitternacht reicht (Start plus Aufgang plus Nachlauf
über 24:00 hinaus), werden am Folgetag abgeschnitten. Die Fensterlogik rechnet
mit Sekunden seit Mitternacht. Für realistische Weckzeiten irrelevant.
