#!/usr/bin/env python3
"""Energiebilanz: monatlich und jahresweise, plus Verbraucher-Aufschluesselung.

Energie wird ueber die tatsaechlichen Messabstaende integriert, nicht ueber eine
feste 1-Minuten-Annahme: solar.csv hat Luecken (Dez 2024 20 %, Aug 2025 27 %),
die eine Zeilenzaehlung als Null-Energie verbucht.

Spalten:
  Solar        = solarerzeugung_in_w       integriert
  Eigenverbr.  = Solar - Einspeisung       selbst genutzter PV-Strom
  Netzbezug    = netzbezug_in_w > 0        integriert
  Einspeisung  = netzbezug_in_w < 0        integriert
  Autarkie     = (Gesamtverbrauch - Netzbezug) / Gesamtverbrauch
  Ges.Verbr.   = stromverbrauch_in_w       integriert

Zeitbasis: zeitpunkt (Epoch) in Europe/Berlin. Die Spalten datum/jahr/monat/tag
des CSV sind UTC (Perl: gmtime) und taugen nicht zur Monatsbildung.

Messausfaelle: stromverbrauch_in_w == 0 ist kein echter Wert (Grundlast nie 0),
ebenso netzbezug_in_w == 0 im Ersatzstrombetrieb. Solche Zeilen werden verworfen.
"""
import pandas as pd
import numpy as np

CSV_PATH = '../solar.csv'
ZEITZONE = 'Europe/Berlin'

# Obergrenze fuer einen Messabstand. Eine 12-Stunden-Luecke mit dem letzten Wert
# fortzuschreiben erzeugt Energie, die nicht gemessen wurde; 3 min deckt die
# regulaeren 1-2-Minuten-Abstaende ab und verliert nur die echten Ausfaelle.
MAX_ABSTAND_MIN = 3.0

SPALTEN = ['zeitpunkt', 'ersatzstrom_ist_aktiv', 'solarerzeugung_in_w',
           'netzbezug_in_w', 'stromverbrauch_in_w',
           'wasser_wp_leistung', 'begleitheizung_leistung',
           'aktuelle_roller_ladeleistung_in_w', 'aktuelle_auto_ladeleistung_in_w',
           'roller_laden_ist_an', 'auto_laden_ist_an',
           'heiz_wp_verdichter_an', 'heizstab_an']

# Heiz-WP und Heizstab haben keinen Leistungsmesspunkt. Die Zustaende stammen aus
# der Abluft-Proxy-Erkennung in 02_erzeuge_csv_aus_logs.pl; die Energie ist
# Zustandszeit x gesetzte Leistung. Erst ab 2026-12 traegt die Erkennung
# (davor schreibt die Firmware Schaltungen ohne Grund ins Log, und die
# Abluft-Proxy-Logik liefert im Sommer dauerhaft Werte ueber der Monatsschwelle).
AB_MONAT = '2026-12'
LEISTUNG_HEIZ_WP_W = 373.0    # Lastsprung-Messung, siehe heiz_wp_verbrauch.py
LEISTUNG_HEIZSTAB_W = 1500.0  # config.h:heizstab_benoetigte_leistung_in_w


def lade():
    df = pd.read_csv(CSV_PATH, index_col=False, low_memory=False,
                     usecols=lambda c: c in SPALTEN)
    df = df[df.zeitpunkt != 0].copy()
    df['ts'] = (pd.to_datetime(df.zeitpunkt, unit='s', utc=True)
                .dt.tz_convert(ZEITZONE).dt.tz_localize(None))
    df = df.sort_values('ts').drop_duplicates('ts').reset_index(drop=True)

    # Messausfaelle
    df = df[df.stromverbrauch_in_w > 0]
    df = df[(df.ersatzstrom_ist_aktiv != 1) | (df.netzbezug_in_w != 0)]

    # Gewicht einer Zeile: Abstand bis zur naechsten Messung, nach oben begrenzt
    df['minuten'] = (df.ts.shift(-1) - df.ts).dt.total_seconds() / 60
    df['minuten'] = df.minuten.clip(lower=0.5, upper=MAX_ABSTAND_MIN)
    df['minuten'] = df.minuten.fillna(df.minuten.median())
    df['jahr'] = df.ts.dt.year
    df['monat'] = df.ts.dt.month
    return df


def kwh(werte, minuten):
    """W x min -> kWh. Fehlt die Spalte im Zeitraum, ist das Ergebnis NaN, nicht 0."""
    if werte is None or werte.notna().sum() == 0:
        return float('nan')
    return float((werte.fillna(0) * minuten).sum() / 60000)


def agg_energie(g):
    solar = kwh(g.solarerzeugung_in_w, g.minuten)
    bezug = kwh(g.netzbezug_in_w.clip(lower=0), g.minuten)
    einsp = kwh(g.netzbezug_in_w.clip(upper=0).abs(), g.minuten)
    gesamt = kwh(g.stromverbrauch_in_w, g.minuten)
    eigenverb = solar - einsp
    autarkie = (1 - bezug / gesamt) * 100 if gesamt > 0 else 0
    return pd.Series({
        'solar_kwh': solar,
        'eigenverb_kwh': eigenverb,
        'bezug_kwh': bezug,
        'einsp_kwh': einsp,
        'autarkie_pct': autarkie,
        'gesamt_kwh': gesamt,
    })


def agg_verbraucher(g):
    """Direkt gemessene Verbraucher. Roller und Auto nur bei erkanntem Betriebsrelais,
    sonst zaehlt der Phasenstrom den Haushalt mit."""
    def nur_bei(g, spalte, bedingung):
        an = pd.to_numeric(g[bedingung], errors='coerce') == 1
        return kwh(g[spalte].where(an), g.minuten)

    heiz_wp, heizstab = zustand_energie(g)
    teile = {
        'ww_wp_kwh': kwh(g['wasser_wp_leistung'], g.minuten),
        'heiz_wp_kwh': heiz_wp,
        'heizstab_kwh': heizstab,
        'begleit_kwh': kwh(g['begleitheizung_leistung'].clip(upper=3000), g.minuten),
        'roller_kwh': nur_bei(g, 'aktuelle_roller_ladeleistung_in_w', 'roller_laden_ist_an'),
        'auto_kwh': nur_bei(g, 'aktuelle_auto_ladeleistung_in_w', 'auto_laden_ist_an'),
    }
    bekannt = [w for w in teile.values() if pd.notna(w)]
    teile['verbraucher_kwh'] = sum(bekannt) if bekannt else float('nan')
    return pd.Series(teile)


def zustand_energie(g):
    """Heiz-WP und Heizstab aus den Zustandsspalten. Vor AB_MONAT nicht belegt.

    Zeilenweise pruefen, nicht am Gruppenanfang: die Jahresgruppe 2026 beginnt im
    Januar und enthaelt ab Dezember gueltige Zeilen.
    """
    ab = pd.Timestamp(AB_MONAT)
    gueltig = g.ts >= ab
    if not gueltig.any():
        return float('nan'), float('nan')
    verdichter = pd.to_numeric(g['heiz_wp_verdichter_an'], errors='coerce')
    stab = pd.to_numeric(g['heizstab_an'], errors='coerce')
    heiz_wp = kwh((verdichter * LEISTUNG_HEIZ_WP_W).where(gueltig), g.minuten)
    heizstab = kwh((stab * LEISTUNG_HEIZSTAB_W).where(gueltig), g.minuten)
    return heiz_wp, heizstab


# Eine Tabelle: Energiebilanz und Verbraucheraufschluesselung zusammen.
# Breite je Spalte = laengster Inhalt (Ueberschrift oder Wert), mindestens 5.
HEADS = ['Solar', 'Eigenv.', 'Bezug', 'Einsp.', 'Autarkie', 'Verbr.',
         'WW-WP', 'Heiz-WP', 'Heizstab', 'Begleit.', 'Roller', 'Auto', 'Summe']
MIN_BREITE = 5
WIDTHS = [max(MIN_BREITE, len(h)) for h in HEADS]

WERT_SPALTEN = ['solar_kwh', 'eigenverb_kwh', 'bezug_kwh', 'einsp_kwh', None,
                'gesamt_kwh', 'ww_wp_kwh', 'heiz_wp_kwh', 'heizstab_kwh',
                'begleit_kwh', 'roller_kwh', 'auto_kwh', 'verbraucher_kwh']


def hl(label_w):
    return ('+' + '-' * (label_w + 2) + '+'
            + '+'.join('-' * (w + 2) for w in WIDTHS) + '+')


def hrow(label, label_w):
    cells = [f' {label:<{label_w}} '] + [f' {h:>{w}} ' for h, w in zip(HEADS, WIDTHS)]
    return '|' + '|'.join(cells) + '|'


def drow(label, label_w, r):
    zellen = []
    for spalte, breite in zip(WERT_SPALTEN, WIDTHS):
        if spalte is None:
            zellen.append(f'{r.autarkie_pct:>{breite - 1}.1f}%')
            continue
        wert = r.get(spalte)
        if pd.isna(wert):
            zellen.append(f'{"—":>{breite}}')
        else:
            zellen.append(f'{round(wert):>{breite}}')
    cells = [f' {label:<{label_w}} '] + [f' {z} ' for z in zellen]
    return '|' + '|'.join(cells) + '|'


VERBRAUCHER_SPALTEN = ['ww_wp_kwh', 'heiz_wp_kwh', 'heizstab_kwh',
                     'begleit_kwh', 'roller_kwh', 'auto_kwh']


def main():
    df = lade()
    monthly = df.groupby(['jahr', 'monat']).apply(agg_energie, include_groups=False).reset_index()
    yearly = df.groupby('jahr').apply(agg_energie, include_groups=False).reset_index()

    monate = df.groupby(['jahr', 'monat']).apply(agg_verbraucher, include_groups=False).reset_index()
    monthly = monthly.merge(monate, on=['jahr', 'monat'], how='left')
    jahre = df.groupby('jahr').apply(agg_verbraucher, include_groups=False).reset_index()
    yearly = yearly.merge(jahre, on='jahr', how='left')

    def tabelle(zeilen, label, label_w):
        print(hl(label_w))
        print(hrow(label, label_w))
        print(hl(label_w))
        vorjahr = None
        for _, r in zeilen.iterrows():
            if label == 'Monat' and vorjahr and vorjahr != r.jahr:
                print(hl(label_w))
            vorjahr = r.jahr
            if label == 'Monat':
                print(drow(f'{int(r.jahr)}-{int(r.monat):02d}', label_w, r))
            else:
                print(drow(str(int(r.jahr)), label_w, r))
        print(hl(label_w))

    print('\nEnergiebilanz monatlich in kWh, Autarkie in %\n')
    tabelle(monthly, 'Monat', 7)

    print('\nEnergiebilanz jahresweise in kWh, Autarkie in %\n')
    tabelle(yearly, 'Jahr', 4)

    summe = monate[VERBRAUCHER_SPALTEN].sum()
    print(f"\n'—' = Wert nicht verfuegbar (Spalte erst spaeter eingefuehrt). "
          f"Autarkie = (Verbrauch - Netzbezug) / Verbrauch.")
    print(f"Heiz-WP und Heizstab erst ab {AB_MONAT}: Energie = Zustandszeit x "
          f"gesetzte Leistung ({LEISTUNG_HEIZ_WP_W:.0f} W / "
          f"{LEISTUNG_HEIZSTAB_W:.0f} W), keine Messung.")
    print(f"Summe der Verbraucher: {round(summe.sum())} kWh "
          f"(WW-WP {round(summe.ww_wp_kwh)}, Heiz-WP {round(summe.heiz_wp_kwh)}, "
          f"Heizstab {round(summe.heizstab_kwh)}, Begleitheizung {round(summe.begleit_kwh)}, "
          f"Roller {round(summe.roller_kwh)}, Auto {round(summe.auto_kwh)})")
    print()


if __name__ == '__main__':
    main()
