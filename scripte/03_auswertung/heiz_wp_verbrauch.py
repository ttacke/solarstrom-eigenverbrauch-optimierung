#!/usr/bin/env python3
"""Heiz-WP-Verbrauch, abgeleitet aus der Warmwasser-WP.

Beide Anlagen sind baugleiche Viessmann Vitocal 060-A (254 L / 178 L). Nur die
Warmwasser-WP haengt an einer Shelly-Plug mit Leistungsmessung
(`wasser_wp_leistung`). Die Heiz-WP hat keinen Messpunkt; ihr Verdichter ist am
netzseitigen Messpunkt nicht von der Grundlast zu trennen.

Vorgehen:
  1. Betriebspunkt der Warmwasser-WP direkt messen (Shelly, Median bei Lauf).
  2. Leistungsbedarf des Heiz-Verdichters ueber Lastspruenge am netzseitigen
     Messpunkt bestimmen: Differenz des Verbrauchs-Medians vor und nach dem
     Start bzw. Stopp, nur in ruhigen Minuten (WW-WP aus, Auto aus,
     Begleitheizung aus). Mittel aus |Start| und |Stopp|.
  3. Verhaeltnis f = P_heiz / P_wasser bilden und mit der Laufzeit aus der
     Abluft-Regel multiplizieren.

Die Laufzeiten kommen aus der Abluft-Proxy-Regel (siehe
monats_uebersicht_verdichter_heizstab.py). Das Relay-Signal ist unbrauchbar:
heiz_verdichter_relay_ist_an ist monatsweise konstant (Maerz 1.0, April-Oktober
0.0, November-Dezember 1.0), also ein Modus und kein Verdichterzustand.

Grenze: f ist eine Messung an einer baugleichen, aber kleineren Anlage
(178 L gegen 254 L). Der Speicher beeinflusst die Laufzeit, nicht die
Verdichterleistung; die Ableitung unterstellt gleiche Kaeltemittelkreise.
Das Ergebnis ist eine Schaetzung, kein Messwert.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[2]
CSV = PROJEKT / 'scripte' / 'solar.csv'
ZEITZONE = 'Europe/Berlin'

MONATSSCHWELLE = {
    1: 9.00, 2: 8.50, 3: 8.80, 4: 9.60, 5: 10.30,
    6: 10.82, 7: 11.34, 8: 11.86, 9: 12.38,
    10: 12.90, 11: 11.00, 12: 10.00,
}

WW_LAEUFT_W = 50.0      # W, darunter Standby der WW-WP
RUHIG_VOR_MIN = 15      # min vor dem Wechsel, die ruhig sein muessen
RUHIG_NACH_MIN = 30     # min nach dem Wechsel
START_FENSTER = (5, 25)
STOP_FENSTER = (2, 15)
VOR_FENSTER = (-15, -2)
VOR_FENSTER_STOP = (-25, -5)


def lade():
    df = pd.read_csv(CSV, index_col=False, low_memory=False,
                     usecols=['zeitpunkt', 'waermepumpen_abluft_temperatur',
                              'stromverbrauch_in_w', 'wasser_wp_leistung',
                              'auto_laden_ist_an', 'begleitheizung_an'])
    df = df[df.zeitpunkt != 0].copy()
    df['ts'] = (pd.to_datetime(df.zeitpunkt, unit='s', utc=True)
                .dt.tz_convert(ZEITZONE).dt.tz_localize(None))
    df = df.sort_values('ts').drop_duplicates('ts').reset_index(drop=True)
    df['abluft'] = pd.to_numeric(df.waermepumpen_abluft_temperatur,
                                 errors='coerce').replace(0, np.nan)
    df['verdichter'] = (df.abluft <= df.ts.dt.month.map(MONATSSCHWELLE)).to_numpy()
    df['ww_laeuft'] = df.wasser_wp_leistung.fillna(0) > WW_LAEUFT_W
    df['ruhig'] = ((df.wasser_wp_leistung.fillna(0) <= WW_LAEUFT_W)
                   & (df.auto_laden_ist_an == 0)
                   & (df.begleitheizung_an == 0))
    return df


def lastspruenge(df, maske, ausschluss, vor, nach):
    """Verbrauchs-Median nach minus vor einem Zustandswechsel, in ruhigen Minuten."""
    wechsel = np.where((~pd.Series(maske).shift(1, fill_value=False)) & maske)[0]
    ruhig = df.ruhig.to_numpy()
    aus = ausschluss.to_numpy()
    werte = []
    for i in wechsel:
        if i < 30 or i > len(df) - 45:
            continue
        if not ruhig[max(0, i - RUHIG_VOR_MIN):i + RUHIG_NACH_MIN].all():
            continue
        if aus[max(0, i - RUHIG_VOR_MIN):i + RUHIG_NACH_MIN].any():
            continue
        danach = df.stromverbrauch_in_w.iloc[i + nach[0]:i + nach[1]].median()
        davor = df.stromverbrauch_in_w.iloc[i + vor[0]:i + vor[1]].median()
        werte.append(danach - davor)
    return np.array(werte)


def leistungen(df):
    start = lastspruenge(df, df.verdichter, df.ww_laeuft,
                         VOR_FENSTER, START_FENSTER)
    stopp = lastspruenge(df, ~df.verdichter, df.ww_laeuft,
                         VOR_FENSTER_STOP, STOP_FENSTER)
    p_heiz = (abs(np.median(start)) + abs(np.median(stopp))) / 2
    ww = df.loc[df.ww_laeuft, 'wasser_wp_leistung']
    return {
        'n_start': len(start),
        'p_start': float(np.median(start)),
        'n_stopp': len(stopp),
        'p_stopp': float(np.median(stopp)),
        'p_heiz_w': float(p_heiz),
        'n_ww': len(ww),
        'p_wasser_w': float(ww.median()),
        'faktor': float(p_heiz / ww.median()),
    }


def monatswerte(df, k):
    df = df.copy()
    df['ym'] = df.ts.dt.strftime('%Y-%m')
    zeilen = []
    for ym, g in df.groupby('ym'):
        minuten = len(g)
        laufzeit_h = g.verdichter.sum() / 60
        ww_kwh = (g.loc[g.ww_laeuft, 'wasser_wp_leistung'].sum() / 60000)
        heiz_kwh = laufzeit_h * k['p_heiz_w'] / 1000
        zeilen.append({'ym': ym, 'minuten': minuten,
                       'laufzeit_h': laufzeit_h,
                       'anteil': g.verdichter.mean(),
                       'ww_kwh': ww_kwh,
                       'heiz_kwh': heiz_kwh})
    return pd.DataFrame(zeilen)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--ab', default='2026-01',
                   help='erster Monat, Default 2026-01 (ab da misst die WW-Plug)')
    a = p.parse_args()

    df = lade()
    von = pd.Timestamp(a.ab)
    df = df[df.ts >= von].reset_index(drop=True)
    if df.empty:
        raise SystemExit(f'Keine Daten ab {a.ab}.')

    k = leistungen(df)
    print('\nLeistungsbedarf aus Lastspruengen am netzseitigen Messpunkt\n')
    print(f"  Heiz-Verdichter Start   n = {k['n_start']:4d}   Median {k['p_start']:+7.0f} W")
    print(f"  Heiz-Verdichter Stopp   n = {k['n_stopp']:4d}   Median {k['p_stopp']:+7.0f} W")
    print(f"  Mittel aus Start/Stopp            {k['p_heiz_w']:7.0f} W")
    print()
    print(f"  Warmwasser-WP (Shelly)  n = {k['n_ww']:4d}   Median {k['p_wasser_w']:7.0f} W")
    print(f"  Faktor Heiz / Wasser              {k['faktor']:7.3f}")

    m = monatswerte(df, k)
    print('\nAbgeleiteter Heiz-WP-Verbrauch monatlich\n')
    kopf = (f"{'Monat':8}{'Laufzeit':>10}{'Anteil':>9}{'WW-WP':>10}"
            f"{'Heiz-WP':>10}{'Summe':>10}")
    print(kopf)
    print('-' * len(kopf))
    for _, r in m.iterrows():
        print(f"{r.ym:8}{r.laufzeit_h:9.0f} h{r.anteil * 100:8.0f} %"
              f"{r.ww_kwh:9.0f} kWh{r.heiz_kwh:9.0f} kWh"
              f"{r.ww_kwh + r.heiz_kwh:9.0f} kWh")
    print('-' * len(kopf))
    print(f"{'Summe':8}{m.laufzeit_h.sum():9.0f} h{'':9}"
          f"{m.ww_kwh.sum():9.0f} kWh{m.heiz_kwh.sum():9.0f} kWh"
          f"{(m.ww_kwh + m.heiz_kwh).sum():9.0f} kWh")
    print(f"\nHeiz-WP-Leistung = {k['faktor']:.3f} x Warmwasser-WP-Leistung "
          f"= {k['p_heiz_w']:.0f} W. Schaetzung, kein Messwert.\n")


if __name__ == '__main__':
    main()
