#!/usr/bin/env python3
"""Monatsuebersicht: wann lief der Verdichter der Heiz-WP, wann der Heizstab.

Pro Monat eine Grafik. X-Achse = Kalendertag, Y-Achse = Uhrzeit. Gefaerbte
Balken markieren die Zustaende, sodass Lage und Dauer ueber den Monat sichtbar
sind.

Quelle: scripte/solar.csv, Spalten
- heiz_wp_verdichter_an   (0/1)
- heizstab_an            (0/1)
- heiz_wp_zwangspause    (0/1)

Die Zustaende werden in 02_erzeuge_csv_aus_logs.pl ermittelt, nicht hier. Die
Erkennungsregeln stehen dort als _ermittle_zustaende(). Dieses Script liest nur
noch die fertigen Spalten und zeichnet. Damit gilt dieselbe Ermittlung fuer jede
Auswertung, die solar.csv nutzt.

Zeitbasis: zeitpunkt ist ein Epoch-Wert, Anzeige in Europe/Berlin. Die Spalten
datum/jahr/monat/tag des CSV sind UTC und taugen nicht zur Monatsbildung.

Leistungen fuer die kWh-Spalte sind gesetzt, nicht gemessen:
Verdichter 373 W (Lastsprung-Messung, siehe heiz_wp_verbrauch.py),
Heizstab 1500 W (config.h:heizstab_benoetigte_leistung_in_w).
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import to_rgb

PROJEKT = Path(__file__).resolve().parents[2]
CSV = PROJEKT / "scripte" / "solar.csv"
ZEITZONE = "Europe/Berlin"

START = pd.Timestamp("2026-12-01")  # frueherer Datenbestand nicht auswertbar

LEISTUNG_VERDICHTER_W = 373.0   # Lastsprung-Messung, siehe heiz_wp_verbrauch.py
LEISTUNG_HEIZSTAB_W = 1500.0    # config.h:heizstab_benoetigte_leistung_in_w

PX_MINUTEN = 10   # Auflösung des Rasters: Minuten je Bildpunkt
PX_HOEHE = 10     # Zeilenhoehe in Bildpunkten
KOPF_HOEHE = 20   # Kopfzeile je Monat: Kennzahlen und Tageszahlen

FARBE_VERDICHTER = "#4a8"
FARBE_HEIZSTAB = "#e8a020"
FARBE_ZWANGSPAUSE = "#c02020"

SPALTEN = ["heiz_wp_verdichter_an", "heizstab_an", "heiz_wp_zwangspause"]


def lade(von, bis):
    df = pd.read_csv(CSV, index_col=False, low_memory=False,
                     usecols=["zeitpunkt"] + SPALTEN)
    df = df[df.zeitpunkt != 0].copy()
    df["ts"] = (pd.to_datetime(df.zeitpunkt, unit="s", utc=True)
                .dt.tz_convert(ZEITZONE).dt.tz_localize(None))
    df = df[(df.ts >= von) & (df.ts < bis)].sort_values("ts")
    df = df.drop_duplicates("ts").reset_index(drop=True)
    for spalte in SPALTEN:
        df[spalte] = pd.to_numeric(df[spalte], errors="coerce")
    return df


def marke(df, spalte):
    return (df[spalte] == 1).fillna(False).to_numpy()


def fenster(df, markierung, mindest_min=1):
    """Zusammenhaengende Minuten als (start, ende) in Tageskoordinaten."""
    lauf = df[markierung]
    if lauf.empty:
        return []
    gruppen = (lauf.ts.diff() > pd.Timedelta(minutes=2)).cumsum()
    ergebnis = []
    for _, g in lauf.groupby(gruppen):
        if len(g) < mindest_min:
            continue
        ergebnis.append((g.ts.iloc[0], g.ts.iloc[-1] + pd.Timedelta(minutes=1)))
    return ergebnis


def raster_zeile(df, markierung, von, breite):
    """Minuten auf 10-Minuten-Bins abbilden; ein Bin ist an, wenn eine Minute an ist."""
    minuten = ((df.ts - von).dt.total_seconds() // 60).to_numpy()
    idx = (minuten // PX_MINUTEN).astype(int)
    zeile = np.zeros(breite, dtype=bool)
    gueltig = (idx >= 0) & (idx < breite)
    np.logical_or.at(zeile, idx[gueltig], markierung[gueltig])
    return zeile


def monatsblock(monat):
    """Rohdaten, drei Zustandsspuren und Kennzahlen eines Monats."""
    von = pd.Timestamp(monat)
    bis = von + pd.offsets.MonthBegin(1)
    df = lade(von, bis)
    if df.empty:
        return None
    markierungen = {s: marke(df, s) for s in SPALTEN}
    breite = von.days_in_month * 1440 // PX_MINUTEN
    return {
        "von": von,
        "breite": breite,
        "spuren": [raster_zeile(df, markierungen[s], von, breite) for s in SPALTEN],
        "kennzahlen": werte_aus(df, markierungen),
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
               f"Zustaende aus solar.csv (ermittelt in 02_erzeuge_csv_aus_logs.pl). "
               f"kWh aus gesetzten Leistungen: Verdichter {LEISTUNG_VERDICHTER_W:.0f} W, "
               f"Heizstab {LEISTUNG_HEIZSTAB_W:.0f} W",
               fontsize=7, va="center", ha="left")

    achse.set_xlim(0, gesamt_breite)
    achse.set_ylim(gesamt_hoehe, 0)
    Path(ziel).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ziel, dpi=100)
    plt.close(fig)


def zeichne_monat(monat, ziel):
    """Ein Monat als Raster, drei Zustaende untereinander. ziel=None: nur Kennzahlen."""
    block = monatsblock(monat)
    if block is None:
        print(f"{monat:%Y-%m}: keine Daten")
        return None
    if ziel is not None:
        zeichne_raster([block], ziel)
    return block["kennzahlen"]


def werte_aus(df, markierungen):
    """Minuten in Stunden und Energie umrechnen."""
    pausen = fenster(df, markierungen["heiz_wp_zwangspause"], 3)
    minuten_pause = sum((e - s).total_seconds() / 60 for s, e in pausen)
    verdichter = markierungen["heiz_wp_verdichter_an"]
    heizstab = markierungen["heizstab_an"]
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
    """Wechsel von Verdichter an nach aus.

    Entspricht der frueheren Abluft-Schwellenpruefung: die Spalte
    heiz_wp_verdichter_an ist genau dann 1, wenn die Abluft unter der
    Monatsschwelle liegt.
    """
    an = marke(df, "heiz_wp_verdichter_an")
    return int(np.sum(an[:-1] & ~an[1:]))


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
