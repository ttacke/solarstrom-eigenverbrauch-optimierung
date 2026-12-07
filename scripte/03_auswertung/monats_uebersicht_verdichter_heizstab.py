#!/usr/bin/env python3
"""Monatsuebersicht: wann lief der Verdichter der Heiz-WP, wann der Heizstab.

Pro Monat eine Grafik. X-Achse = Kalendertag, Y-Achse = Uhrzeit. Gefaerbte
Balken markieren die Zustaende, sodass Lage und Dauer ueber den Monat sichtbar
sind.

Quellen: scripte/solar.csv
- waermepumpen_abluft_temperatur          (0 = fehlend)
- heizungs_temperatur_differenz_in_grad   (Vor-/Ruecklauf)
- l2_strom_ma + l2_solarstrom_ma          (L2, Messpunkt netzseitig)

Regel 1 Verdichter laeuft: Abluft <= Monatsschwelle und Abluft != 0.
Regel 2 Zwangspause: Abluft springt innerhalb von 2 min um >= SPRUNG_K ueber
  die Monatsschwelle und bleibt dort. Das ist ein Gerätezustand, die Steuerung
  sieht ihn nicht. heizung_relay_ist_an ist dafuer unbrauchbar, es kann 0 sein
  waehrend die WP laeuft.
Regel 3 Heizstab: Vorlauf-DeltaT steigt um mindestens DT_ANSTIEG_K innerhalb
  von DT_FENSTER_MIN Minuten und L2 liegt ueber L2_GRUNDLAST.
  heizungsunterstuetzung_an und hs1 sind unbrauchbar (dauerhaft 1 = Freigabe).

  Bewusst kumulativer Anstieg statt Rate: DeltaT ist auf 0.533 K quantisiert
  ((raw-540)/1.875), eine Quantisierungsstufe pro 5 min ergibt 0.107 K/min.
  Eine Rate-Schwelle, die dieses Rauschen abweist, weist auch den echten
  Anstieg ab (6.12.2026: 20.8 -> 24.0 K in 20 min = 0.16 K/min). Ueber 20 min
  trennt der kumulative Anstieg: Sommer 0 Treffer, Winter 19-76 je Monat.

Grenze: L2 ist eine Summenlast am netzseitigen Messpunkt. Die Zuordnung zum
Heizstab ist eine Kombinationsregel, kein direkter Messwert. Einzelne
Lastspitzen anderer Verbraucher koennen als Heizstab gelesen werden. Umgekehrt
kann ein Heizstab-Lauf ohne DeltaT-Anstieg (Kessel bereits heiss) unentdeckt
bleiben.

Zeitbasis: zeitpunkt ist ein Epoch-Wert, Anzeige in Europe/Berlin.
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import to_rgb

PROJEKT = Path("~/workspace/solarstrom-eigenverbrauch-optimierung").expanduser()
CSV = PROJEKT / "scripte" / "solar.csv"
ZEITZONE = "Europe/Berlin"
SPANNUNG_V = 230

MONATSSCHWELLE = {
    1: 9.00, 2: 8.50, 3: 8.80, 4: 9.60, 5: 10.30,
    6: 10.82, 7: 11.34, 8: 11.86, 9: 12.38,
    10: 12.90, 11: 11.00, 12: 10.00,
}  # spiegelt config.h:heizung_max_ablufttemperatur_wenn_aktiv(monat)

START = pd.Timestamp("2026-12-01")  # frueherer Datenbestand nicht auswertbar

SPRUNG_K = 3.0          # Mindestsprung der Abluft fuer eine Zwangspause
SPRUNG_MIN = 2          # Zeitfenster fuer den Sprung
PAUSE_MIN = 3           # Mindestdauer oberhalb der Schwelle
DT_ANSTIEG_K = 1.6      # K, kumulierter DeltaT-Anstieg im Fenster
DT_FENSTER_MIN = 20     # min, Fensterbreite fuer den Anstieg
L2_GRUNDLAST = 800.0    # W, darunter ueberwiegt fallendes DeltaT

LEISTUNG_VERDICHTER_W = 380.0   # Anwendervorgabe
LEISTUNG_HEIZSTAB_W = 1500.0    # config.h:heizstab_benoetigte_leistung_in_w

PX_MINUTEN = 10   # Auflösung des Rasters: Minuten je Bildpunkt
PX_HOEHE = 10     # Zeilenhoehe in Bildpunkten
KOPF_HOEHE = 20   # Kopfzeile je Monat: Kennzahlen und Tageszahlen

FARBE_VERDICHTER = "#4a8"
FARBE_HEIZSTAB = "#e8a020"
FARBE_ZWANGSPAUSE = "#c02020"


def lade(von, bis):
    spalten = ["zeitpunkt", "waermepumpen_abluft_temperatur",
               "heizungs_temperatur_differenz_in_grad",
               "l2_strom_ma", "l2_solarstrom_ma"]
    df = pd.read_csv(CSV, index_col=False, low_memory=False, usecols=spalten)
    df = df[df.zeitpunkt != 0].copy()
    df["ts"] = (pd.to_datetime(df.zeitpunkt, unit="s", utc=True)
                .dt.tz_convert(ZEITZONE).dt.tz_localize(None))
    df = df[(df.ts >= von) & (df.ts < bis)].sort_values("ts")
    df["abluft"] = pd.to_numeric(df.waermepumpen_abluft_temperatur,
                                 errors="coerce").replace(0, np.nan)
    df["delta"] = pd.to_numeric(df.heizungs_temperatur_differenz_in_grad,
                                errors="coerce")
    l2_ma = (pd.to_numeric(df.l2_strom_ma, errors="coerce").fillna(0)
             + pd.to_numeric(df.l2_solarstrom_ma, errors="coerce").fillna(0))
    df["l2_w"] = l2_ma / 1000 * SPANNUNG_V
    df["schwelle"] = df.ts.dt.month.map(MONATSSCHWELLE)
    return df.reset_index(drop=True)


def markiere_verdichter(df):
    """Abluft unter der Monatsschwelle und vorhanden."""
    return (df.abluft.notna() & (df.abluft <= df.schwelle)).to_numpy()


def markiere_zwangspause(df):
    """Sprung ueber die Schwelle mit anschliessendem Halten oberhalb."""
    abluft = df.abluft.to_numpy()
    schwelle = df.schwelle.to_numpy()
    anzahl = len(df)
    marke = np.zeros(anzahl, dtype=bool)
    for i in range(anzahl):
        if np.isnan(abluft[i]) or abluft[i] <= schwelle[i]:
            continue
        # Referenzwert innerhalb der letzten SPRUNG_MIN Minuten vor dem Sprung
        frueher = abluft[max(0, i - SPRUNG_MIN):i]
        frueher = frueher[~np.isnan(frueher)]
        if not len(frueher):
            continue
        if abluft[i] - frueher.min() < SPRUNG_K:
            continue
        # Halten oberhalb pruefen
        spaeter = abluft[i:i + PAUSE_MIN + 1]
        if np.isnan(spaeter).any() or (spaeter <= schwelle[i]).any():
            continue
        ende = i
        while ende < anzahl and not np.isnan(abluft[ende]) \
                and abluft[ende] > schwelle[ende]:
            marke[ende] = True
            ende += 1
        i = ende
    return marke


def markiere_heizstab(df):
    """DeltaT steigt kumuliert und L2 ueber Grundlast."""
    anstieg = df.delta - df.delta.shift(DT_FENSTER_MIN)
    return ((anstieg >= DT_ANSTIEG_K) & (df.l2_w >= L2_GRUNDLAST)).to_numpy()


def fenster(df, marke, mindest_min=1):
    """Zusammenhaengende Minuten als (start, ende) in Tageskoordinaten."""
    lauf = df[marke]
    if lauf.empty:
        return []
    gruppen = (lauf.ts.diff() > pd.Timedelta(minutes=2)).cumsum()
    ergebnis = []
    for _, g in lauf.groupby(gruppen):
        if len(g) < mindest_min:
            continue
        ergebnis.append((g.ts.iloc[0], g.ts.iloc[-1] + pd.Timedelta(minutes=1)))
    return ergebnis


def raster_zeile(df, marke, von, breite):
    """Minuten auf 10-Minuten-Bins abbilden; ein Bin ist an, wenn eine Minute an ist."""
    minuten = ((df.ts - von).dt.total_seconds() // 60).to_numpy()
    idx = (minuten // PX_MINUTEN).astype(int)
    zeile = np.zeros(breite, dtype=bool)
    gueltig = (idx >= 0) & (idx < breite) & ~np.isnan(minuten)
    np.logical_or.at(zeile, idx[gueltig], marke[gueltig])
    return zeile


def monatsblock(monat):
    """Rohdaten, drei Zustandsspuren und Kennzahlen eines Monats."""
    von = pd.Timestamp(monat)
    bis = von + pd.offsets.MonthBegin(1)
    df = lade(von, bis)
    if df.empty:
        return None
    verdichter = markiere_verdichter(df)
    zwangspause = markiere_zwangspause(df)
    heizstab = markiere_heizstab(df)
    breite = von.days_in_month * 1440 // PX_MINUTEN
    return {
        "von": von,
        "breite": breite,
        "spuren": [raster_zeile(df, m, von, breite)
                   for m in (verdichter, heizstab, zwangspause)],
        "kennzahlen": werte_aus(df, verdichter, zwangspause, heizstab),
    }


NAMEN = ["Verdichter", "Heizstab", "Zwangspause"]
FARBEN = [FARBE_VERDICHTER, FARBE_HEIZSTAB, FARBE_ZWANGSPAUSE]
RAND_LINKS, RAND_OBEN, RAND_UNTEN, RAND_RECHTS = 200, 8, 52, 20
ABSTAND = 10  # Bildpunkte zwischen zwei Monatsbloecken


def block_hoehe():
    return KOPF_HOEHE + len(NAMEN) * PX_HOEHE


def zeichne_raster(bloecke, ziel):
    """Monate untereinander, je Monat die drei Zustaende als eigene Zeile."""
    bloecke = [b for b in bloecke if b is not None]
    if not bloecke:
        return
    breite_max = max(b["breite"] for b in bloecke)
    gesamt_breite = breite_max + RAND_LINKS + RAND_RECHTS
    gesamt_hoehe = (RAND_OBEN + len(bloecke) * (block_hoehe() + ABSTAND)
                    + RAND_UNTEN)
    bild = np.full((gesamt_hoehe, gesamt_breite, 3), 255, dtype=np.uint8)
    rgb = [tuple(int(round(255 * k)) for k in to_rgb(farbe)) for farbe in FARBEN]
    leiste = np.array([246, 246, 246], dtype=np.uint8)

    for nummer, block in enumerate(bloecke):
        oben_block = RAND_OBEN + nummer * (block_hoehe() + ABSTAND)
        for spalte, (spur, farbe) in enumerate(zip(block["spuren"], rgb)):
            oben = oben_block + KOPF_HOEHE + spalte * PX_HOEHE
            reihe = np.where(spur[:, None], np.array(farbe, dtype=np.uint8),
                             leiste)
            bild[oben:oben + PX_HOEHE,
                 RAND_LINKS:RAND_LINKS + block["breite"]] = reihe

    fig = plt.figure(figsize=(gesamt_breite / 100, gesamt_hoehe / 100), dpi=100)
    achse = fig.add_axes([0, 0, 1, 1])
    achse.imshow(bild, interpolation="nearest")
    achse.set_axis_off()

    for nummer, block in enumerate(bloecke):
        von = block["von"]
        k = block["kennzahlen"]
        oben_block = RAND_OBEN + nummer * (block_hoehe() + ABSTAND)
        achse.text(RAND_LINKS, oben_block + 7,
                   f"{von:%m/%Y}   "
                   f"Verdichter {k['wp_std']:.0f} h = {k['wp_kwh']:.1f} kWh   "
                   f"Heizstab {k['hs_std']:.1f} h = {k['hs_kwh']:.1f} kWh   "
                   f"Zwangspause {k['pause_std']:.1f} h in "
                   f"{k['pause_n']} Blöcken   "
                   f"WP-Aus-Schwellen {k['schwellen']}",
                   fontsize=7, ha="left", va="center")
        for spalte, name in enumerate(NAMEN):
            oben = oben_block + KOPF_HOEHE + spalte * PX_HOEHE
            achse.text(RAND_LINKS - 8, oben + PX_HOEHE / 2,
                       f"{name}", fontsize=6.5, ha="right", va="center")
        for tag in range(1, von.days_in_month + 1):
            x = RAND_LINKS + (tag - 1) * 144
            achse.text(x + 2, oben_block + KOPF_HOEHE - 5, str(tag),
                       fontsize=5, va="bottom")
            achse.plot([x, x], [oben_block + KOPF_HOEHE - 3,
                                oben_block + KOPF_HOEHE - 1],
                       color="#888", lw=0.4)

    achse.text(RAND_LINKS, gesamt_hoehe - 30,
               f"1 px = {PX_MINUTEN} min, Zeile = {PX_HOEHE} px. "
               f"Verdichter = Abluft ≤ Monatsschwelle · "
               f"Heizstab = ΔT +{DT_ANSTIEG_K} K in {DT_FENSTER_MIN} min und "
               f"L2 ≥ {L2_GRUNDLAST:.0f} W · "
               f"Zwangspause = Abluft +{SPRUNG_K:.0f} K über Schwelle, "
               f"≥ {PAUSE_MIN} min",
               fontsize=7, va="center", ha="left")

    achse.set_xlim(0, gesamt_breite)
    achse.set_ylim(gesamt_hoehe, 0)
    Path(ziel).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ziel, dpi=100)
    plt.close(fig)


def zeichne_monat(monat, ziel):
    """Ein Monat als Raster, drei Zustaende untereinander."""
    block = monatsblock(monat)
    if block is None:
        print(f"{monat:%Y-%m}: keine Daten")
        return None
    zeichne_raster([block], ziel)
    return block["kennzahlen"]


def werte_aus(df, verdichter, zwangspause, heizstab):
    """Minuten in Stunden und Energie umrechnen."""
    pausen = fenster(df, zwangspause, PAUSE_MIN)
    minuten_pause = sum((e - s).total_seconds() / 60 for s, e in pausen)
    return {
        "wp_std": verdichter.sum() / 60,
        "wp_kwh": verdichter.sum() / 60 * LEISTUNG_VERDICHTER_W / 1000,
        "hs_std": heizstab.sum() / 60,
        "hs_kwh": heizstab.sum() / 60 * LEISTUNG_HEIZSTAB_W / 1000,
        "pause_std": minuten_pause / 60,
        "pause_n": len(pausen),
        "schwellen": schwellen_ueberschreitungen(df),
    }


def schwellen_ueberschreitungen(df):
    """Wechsel von Abluft unter nach über die Monatsschwelle."""
    unter = (df.abluft <= df.schwelle).to_numpy()
    return int(np.sum((~unter[:-1]) & unter[1:]))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("monate", nargs="*",
                   help="JJJJ-MM, leer = alle Monate ab 2026-12 bis letzter Monat")
    p.add_argument("-o", "--verzeichnis", default=None)
    p.add_argument("-e", "--einzelbild", default=None,
                   help="alle Monate als Raster in EIN PNG")
    a = p.parse_args()

    zielverzeichnis = Path(a.verzeichnis).expanduser() if a.verzeichnis \
        else PROJEKT / "scripte" / "03_auswertung"
    zielverzeichnis.mkdir(parents=True, exist_ok=True)
    if a.monate:
        monate = [pd.Timestamp(m) for m in a.monate]
    else:
        letzter = lade(START, pd.Timestamp("2030-01-01"))
        ende = letzter.ts.max().to_period("M").to_timestamp()
        monate = list(pd.date_range(START, ende, freq="MS"))
    frueher = [m for m in monate if m < START]
    if frueher:
        print(f"Erst ab {START:%Y-%m} auswertbar. Übersprungen: "
              f"{', '.join(f'{m:%Y-%m}' for m in frueher)}")
        monate = [m for m in monate if m >= START]
    if not monate:
        raise SystemExit(f"Keine Monate ab {START:%Y-%m} in den Daten.")

    kopf = ("Monat    WP h    WP kWh  Pause h  Pause n  Schwellen  "
            "HS h    HS kWh")
    print(kopf)
    print("-" * len(kopf))
    ergebnisse = []
    for monat in monate:
        ziel = zielverzeichnis / f"monat_verdichter_heizstab_{monat:%Y-%m}.png"
        if a.einzelbild:
            ziel = None
        k = zeichne_monat(monat, ziel)
        if k is None:
            continue
        ergebnisse.append((monat, k))
        print(f"{monat:%Y-%m}  {k['wp_std']:7.1f}  {k['wp_kwh']:7.1f}  "
              f"{k['pause_std']:7.1f}  {k['pause_n']:7d}  {k['schwellen']:9d}  "
              f"{k['hs_std']:6.1f}  {k['hs_kwh']:7.1f}")
    if ergebnisse:
        summe = {s: sum(k[s] for _, k in ergebnisse) for s in ergebnisse[0][1]}
        print("-" * len(kopf))
        print(f"{'Summe':7}  {summe['wp_std']:7.1f}  {summe['wp_kwh']:7.1f}  "
              f"{summe['pause_std']:7.1f}  {summe['pause_n']:7d}  "
              f"{summe['schwellen']:9d}  {summe['hs_std']:6.1f}  "
              f"{summe['hs_kwh']:7.1f}")

    if a.einzelbild:
        ziel = Path(a.einzelbild).expanduser()
        ziel.parent.mkdir(parents=True, exist_ok=True)
        zeichne_raster([monatsblock(m) for m in monate], ziel)
        print(f"\nEinzelbild: {ziel}")
