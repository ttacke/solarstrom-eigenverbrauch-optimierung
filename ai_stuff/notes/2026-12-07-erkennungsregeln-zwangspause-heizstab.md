# 2026-12-07 — Erkennungsregeln WP-Zwangspause und Heizstab, Monatsraster

## Zusammenfassung

Zwei Erkennungsregeln aus Messwerten abgeleitet und in die Projekt-CLAUDE.md
eingetragen, plus ein Auswertungsscript, das sie pro Monat als Raster zeigt.

**Regel 1 — WP-Zwangspause:** ausschließlich über `waermepumpen_abluft_temperatur`
erkennbar. Signatur: Sprung über die Monatsschwelle, Halten oberhalb, Rückfall.
Das Relay-Signal ist untauglich. Die Unterscheidung „Gerät" vs. „Steuerung" ist aus
den Logdaten **nicht** ableitbar — das Label liefert nur die Anzeige am Gerät.

**Regel 2 — Heizstab:** `heizungsunterstuetzung_an` und `hs1` sind unbrauchbar
(dauerhaft 1 = Freigabe). Erkennung über ΔT **und** L2 gemeinsam.

**Widerlegt:** ΔT-Rate korreliert nicht mit L2. r = +0.08 über den ganzen Dezember
(n=6865), r = +0.10 über 22 Fenster mit konstanter Abluft und L2-Streuung ≥ 300 W,
r = +0.04 in 75 Kontrollfenstern ohne Lastwechsel. Einzelfenster mit r = +0.48
(6.12. 13:00–17:15) sind kein Muster.

**Tragfähig:** ΔT-Richtung kombiniert mit L2-Niveau.

| L2 | n | ΔT steigend | ΔT fallend | mittlere ΔT-Rate |
|---|---|---|---|---|
| < 800 W | 6073 | 14.7 % | 18.0 % | −0.008 K/min |
| 800–1600 W | 1353 | 20.6 % | 9.5 % | +0.017 K/min |
| 1600–2500 W | 574 | 30.3 % | 18.1 % | +0.015 K/min |
| > 2500 W | 463 | 24.6 % | 11.0 % | +0.017 K/min |

## Ereignis 2026-12-06

Beobachtung des Anwenders: 14:05 CET Zwangspause der Heiz-WP, vom Gerät, nicht von
der Steuerung. Kessel 41 °C um 14:07, 44 °C um 15:10, Abschaltschwelle Heizstab 45 °C.

| Zeit CET | Messung |
|---|---|
| 14:03:50 | Abluft 4.6 °C (unter Schwelle 10.0) |
| 14:04:50 | Abluft 11.1 °C, `heiz_verdichter: AUS` |
| 14:04–14:27 | Abluft 11.1 → 14.4 °C |
| 14:27:50 | Abluft 5.4 °C, `heiz_verdichter: AN` |

Dauer 23 min. `heizung_relay_ist_an` = 0 im gesamten Fenster. Das Script findet
diesen Block als px 804–806 bei 10 min/px.

## Datenbefunde, die Annahmen korrigieren

- **`heiz_verdichter: AUS` im Verbraucher-Log ist keine Schaltung**, sondern die
  Proxy-Erkennung (`verbraucher_api.h:977ff`): Abluft > Monatsschwelle →
  `heizung_ist_an = false`. Das Log bestätigt nur, was der Sensor zeigt.
- **`heizstab>aus>TempDiffHoch` existiert im Repo nicht.** Nur `heizstab>im normalfall
  erlauben` (`verbraucher_api.h:1026`) und `schalte heizstab: ` (`:420`). Vorkommen:
  22× im November-Log, **0× im Dezember-Log**. Die SD-Firmware ist neuer als der
  Repo-Stand.
- **Minute 15:10:51 am 6.12. fehlt im Roh-Log** (`anlage_log-2026-12.csv`:
  1796566191 → 1796566311). Aufzeichnungslücke, kein CSV-Artefakt.
- **Kesseltemperatur ist in den Daten nicht enthalten.** Kein Feld dafür. ΔT ist
  Vorlauf−Rücklauf, nicht Kessel. Die 45-°C-Abschaltschwelle ist aus `solar.csv`
  nicht prüfbar.
- **ΔT ist auf 0.533 K quantisiert** (`(raw-540)/1.875`). Eine Quantisierungsstufe
  pro 5 min ergibt 0.107 K/min. Eine Rate-Schwelle, die dieses Rauschen abweist,
  weist auch den echten Anstieg ab (0.16 K/min). Deshalb kumulativer Anstieg.

## Script

`scripte/03_auswertung/monats_uebersicht_verdichter_heizstab.py`

Raster statt Liniendiagramm: je Messwert eine Zeile à 10 px, 1 px = 10 min.
Ein Monat mit 31 Tagen ist 4464 px breit. Erst ab 2026-12 (`START`), frühere Monate
werden mit Hinweis übersprungen.

```
python3 03_auswertung/monats_uebersicht_verdichter_heizstab.py            # Tabelle + je Monat PNG
python3 03_auswertung/monats_uebersicht_verdichter_heizstab.py -e alle.png  # alle Monate als Raster
```

Dezember 2026: WP 122.4 h = 46.5 kWh, Heizstab 4.1 h = 6.1 kWh, Zwangspause 1.9 h
in 6 Blöcken, 15 Schwellen-Übergänge. Energie ist Laufzeit × gesetzte Leistung
(380 W / 1500 W), keine Messung.

## Fehler, die beim Bau auftraten

1. Heizstab-Regel in erster Fassung rate-basiert (≥ 0.05 K/min) → 109 Fenster im
   Juni bei konstantem ΔT. Die Regel maß Quantisierungsrauschen.
2. `Path("~/...")` expandiert `~` nicht → `FileNotFoundError` beim `savefig`.
3. `--verzeichnis` ebenfalls nicht expandiert, fehlende Verzeichnisse nicht angelegt.
4. `#4a8` (Kurz-Hex) bricht `int(x,16)` → `to_rgb` verwenden.
5. Legende lag im Kopfbereich, weil die Y-Achse invertiert ist.

## Offen

- **Juni–August sind mit diesen Regeln nicht auswertbar.** Abluft liegt dort
  dauerhaft über der Monatsschwelle (14.8–24.5 °C gegen 10.8–11.9 °C), Verdichter
  und Heizstab ergeben 0. Artefakt der Proxy-Logik, kein Messergebnis.
- **Februar/März hatten mehr Pausenzeit als WP-Laufzeit** (104 h bei 331 h; 113 h
  bei 341 h, 145 bzw. 88 Blöcke). Ungeprüft, ob das reale Häufung ist oder die
  Sprungregel Regelpausen mitzählt. Mit `START = 2026-12` nicht mehr im Ausgabebereich,
  aber im Altbestand vorhanden.
- **Rasterzählung weicht von der Tabelle ab:** Blockbreiten in px ergeben 3.0 h,
  die Minutenwerte 1.9 h. Ursache: 10-Minuten-Bins runden auf. Die Tabellenwerte
  sind die belastbare Zahl, das Raster ist qualitativ.
- **Die 106 Zwangspausen im Januar** sind ungeprüft. Bei 43744 Messzeilen und
  106 Treffern 0.24 % — plausibel, aber nicht validiert.

## Bezug

Anschluss an WORKLOG `2026-10-31 (Nachtrag) — 30-min-Not-Aus ist Eigenverhalten
der WP`. Dort war offen: „feinerer Detektor auf Abluft-Flanken (nicht ΔT), dann
AUS-/AN-Dauern vor/nach den Zäsuren vergleichen." Regel 1 ist genau dieser
Flanken-Detektor. Der Vergleich der Dauern vor/nach den Zäsuren steht noch aus.
