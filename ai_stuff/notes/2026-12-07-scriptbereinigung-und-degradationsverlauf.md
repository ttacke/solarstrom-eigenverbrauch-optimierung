# Scriptbereinigung 03_auswertung + Degradationsverlauf

Datum: 2026-12-07

## Zusammenfassung

`scripte/03_auswertung/` auf neun Scripts reduziert. Alle Scripts, die Heizstab-
oder Heiz-WP-Zustände darstellten, entfernt — diese Aufgabe deckt
`monats_uebersicht_verdichter_heizstab.py` allein ab. Fünf der verbleibenden
Scripts hatten Diskrepanzen zum aktuellen Wissensstand und wurden korrigiert.

Degradationsverlauf der BYD HVS 7.7 ausgewertet: **abflachend, nicht linear.**

## Scriptbereinigung

### Entfernt (Archiv in lokaler Notizablage, `03_auswertung_archiv_2026-12-07/`)

`abluft_heizstab_mehrere_tage.py`, `abluft_mehrere_tage.py`,
`heizstab_zyklus_pruefung.py`, `heizung_wp_chart.py`, `hysterese_test.py`,
`schwelle_verteilung.py`, `verbraucher_analyse.py` sowie die zwei zugehörigen PNGs.

`ueberlauf_monitoring.py` behalten: prüft die An-Signale aller sechs Verbraucher,
Heizstab und Heizungs-WP sind dort nur Teilmenge.

### Nach Commit `9ced8cf` (2026-12-07 12:51) wieder entfernt

Der Commit hat drei der fünf gefixten Scripts gelöscht, die Fixes sind damit
nicht im Arbeitsbaum:

| Script | Fix war | Erkenntnis, jetzt nur hier |
|---|---|---|
| `ueberlauf_monitoring.py` | `LADEN_SPALTE["heizstab"] = None` | Heizstab-Spalte war dauerhaft „aktiv"; Log-Auswertung selbst war korrekt |
| `speicher_erweiterung_analyse.py` | Ladegrenze 90 % SoC, Spalte „Speicherbar" | 18.0 kWh einspeisungsfähig, 14.5 kWh nutzbar = 4.80 EUR/Jahr; 2.65 kWh Zusatzspeicher tragen bei Tagesziel 90 % praktisch nichts |
| `solar_vorhersage.py` | — | Faktor = effektive Anlagenfläche, saisonal getrennt |

Wiederherstellung: `git show 9ced8cf^:scripte/03_auswertung/<datei>`, dann Fix erneut anwenden.

### Korrigiert und im Arbeitsbaum verblieben

| Script | Änderung | Beleg |
|---|---|---|
| `solar_tages_chart.py` | `utc=True` + `tz_convert("Europe/Berlin")` | 124670 von 1840878 Zeilen hatten falsches Tagesdatum |
| `maxlast.py` | Begründung 6500 W korrigiert | `config.h:104` nennt 9000 W als Auslegung, 6500 W ist Ausschaltgrenze |
| `batterie_degradation.py` | `NOMINAL_KWH = 7.68` | `config.h:akku_groesse_in_wh = 7680` |

### Ergebnis Speicher-Erweiterung nach Fix

Über 2026: 18.0 kWh einspeisungsfähig bei realem SoC < 90 %, davon 14.5 kWh
nutzbar = 4.80 EUR/Jahr bei 0.33 EUR/kWh. 2.65 kWh Zusatzspeicher tragen bei
Tagesziel 90 % praktisch nichts, weil der reale Akku an Einspeisungs-Minuten
im Mittel bereits nahe 90 % liegt.

## Degradationsverlauf

### Methode

`batterie_degradation.py`: Halbzyklen aus SoC-Extrema, Energie integriert,
auf 1000 ‰ Hub normiert. 2070 gültige Halbzyklen aus 44 Monaten (2023-04 bis 2026-12).

**Monatsmediane sind als Trendgrundlage unbrauchbar:** IQR 0.819 kWh ist größer
als der Gesamtverlust 0.81 kWh. Zusätzlich saisonaler Effekt von ±0.27 kWh
(Wintermonate ~0.27 kWh unter Sommer).

### Ergebnis

Nur Mai–Sep, je 5 Monate pro Jahr, gleiche Jahreszeit:

| Jahr | Median Kapazität |
|---|---|
| 2023 | 7.421 kWh |
| 2024 | 7.140 kWh |
| 2025 | 6.923 kWh |
| 2026 | 6.730 kWh |

Jahresdifferenzen: **−0.281 → −0.217 → −0.194 kWh**. Jede Rate kleiner als die
vorige — linearer Verlauf verlangt konstante Differenzen, ist damit widerlegt.

Modellvergleich (20 Sommer-Monate):

| Modell | R² | AIC |
|---|---|---|
| sqrt `a+b·√t` | 0.8685 | −83.93 |
| linear | 0.8565 | −82.19 |
| quadratisch | 0.8659 | −81.53 |
| log | 0.8485 | −81.09 |

Aktuelle Sommer-Steigung −0.252 kWh/Jahr = −3.3 %/Jahr.

### Grenzen

- **Zyklisch vs. kalendarisch nicht trennbar.** 551 Vollzyklen in 4 Jahren; ohne
  Vergleichsanlage oder Ruhephase kein Anteil bestimmbar.
- **Extrapolation unbrauchbar.** Lineare Sommer-Steigung über 39.7 Jahre ergibt
  −2.32 kWh, also negative Kapazität.
- **Saisoneffekt 0.27 kWh ungeklärt.** Kandidaten: Temperatur, Zyklustiefe
  (Median 0.54 → 0.65), SOC-Kalibrierung. Zyklustiefe schwach belegt:
  r = −0.034 zwischen Hub und geschätzter Kapazität.
- **Anfangsverlust ist Definitionsgröße, kein Messwert.** Der Fit liefert
  Achsenabschnitt 7.56 kWh (linear) / 7.96 kWh (sqrt) gegen `NOMINAL_KWH = 7.68`.
  Der Wert „2023-07 +0.4 %" entsteht aus der Wahl des Nennwerts.

### Einordnung ohne Bewertung

10.9 % Verlust nach 551 Vollzyklen = 0.0198 %/Vollzyklus. LFP-Herstellerdaten
nennen 0.002–0.005 %/Vollzyklus bis 80 % Restkapazität. Faktor 4–10 darüber.
Ursachenkandidaten: Zelltemperatur, Ladehub bis 100 %, Schätzfehler des Verfahrens.

## Offene Punkte

- [ ] `astral` fehlt im Container → `ueberlauf_monitoring.py` nur syntaxgeprüft
- [ ] „Speicherbar" in `speicher_erweiterung_analyse.py` ist Näherung
      (`SoC < 89.95 %`), kein Tagesziel-Modell — 18 kWh sind Obergrenze
- [ ] Degradation: Verfahren mit unabhängiger Kapazitätsmessung (vollständige
      Entladung) gegenprüfen; 0.82 kWh IQR ist zu groß für Monatsaussagen
- [ ] Saisoneffekt 0.27 kWh: Temperatur gegen Zyklustiefe trennen
- [ ] `PROJEKT`-Pfad in `monats_uebersicht_verdichter_heizstab.py` zeigt auf
      `~/workspace/...`; hier nur per Symlink bedient
- [ ] `CLAUDE.md` aktualisiert, aber Script-Liste gegen `ls` nicht erneut geprüft
