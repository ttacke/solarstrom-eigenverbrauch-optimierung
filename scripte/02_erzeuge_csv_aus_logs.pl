#!/usr/bin/perl
use strict;
use warnings;
$| = 1;

sub _hole_daten {
    my $daten = [];
    my @files = ();
    print "Hole Daten...\n";
    opendir(my $dh, '../sd-karteninhalt') or die $!;
    while(my $filename = readdir($dh)) {
        next if($filename !~ m/^anlage_log\-\d{4}\-\d{2}\.csv$/);

        push(@files, $filename);
    }
    closedir($dh);
    if(!scalar(@files)) {
        die "Bitte erst 'download_der_daten_der_zentrale.pl [IP]' ausfuehren\n";
    }

    my $fehler = 0;
    my $last_error_line = '';
    my $i = 0;
    foreach my $filename (sort(@files)) {
        my $fh;
        if(!open($fh, '<', "../sd-karteninhalt/$filename")) {
            die "Fehler: $!\n";
        }
        $/ = "\n";
        while(my $line = <$fh>) {
            $i++;
            printf("\r%3.2f Mio zeilen", $i / 1000000) if($i % 10000 == 0);
            chomp($line);
            if($line =~ /\.\./ || $line !~ /^\d{10}/) {
                # warn $line;
                $last_error_line = $line;
                $fehler++;
                next;
            }
            my @e = $line =~ m/^(\d{10,}),(e[234]),([\-\d]+),([\-\d]+),(\d+),(\d+),(\d+),([\-\d]+),([\-\d]+),([\-\d]+),(\d+),(\d+),(?:(\d+),|)(?:(\d+),(\d+),(\d+),|)/;
            if(!scalar(@e)) {
                # warn $line;
                $last_error_line = $line;
                $fehler++;
                next;
            }

            my @w = $line =~ m/,w[2],(\d+),(\d+)(?:,(\d+)|)/;
            if(!scalar(@w)) {
                # warn $line;
                $last_error_line = $line;
                $fehler++;
                next;
            }

            my @t = $line =~ m/,kb?1([\-\d\.]+),([\d\.]+),kl?1([\-\d\.]+),([\d\.]+)(?:,hs(\d),(\d+)|)/;

            my @auto    = $line =~ m/,va[4],([a-z]+),([a-z]+),([a-z]+),([\d\.]+),([\d\.]+),([\d\.]+),([a-z]+),([a-z]+)/;
            my @roller  = $line =~ m/,vb[8],([a-z]+),([a-z]+),([a-z]+),([\d\.]+),([\d\.]+),([\d\.]+),([a-z]+),([a-z]+),([a-z]+)/;
            my @begleitheiz = $line =~ m/,vc[12],([a-z]+),([\d]+),([a-z]+),([\d]+)(?:,([\d]+)|)/;

            my @d = gmtime($e[0]);
            my $neu = {
                zeitpunkt                             => $e[0],
                datum                                 => sprintf("%04d-%02d-%02d", $d[5] + 1900, $d[4] + 1, $d[3]),
                minute                                => sprintf('%02d', $d[1]),
                stunde                                => sprintf('%02d', $d[2]),
                tag                                   => sprintf('%02d', $d[3]),
                monat                                 => sprintf('%02d', $d[4] + 1),
                jahr                                  => sprintf('%d', $d[5] + 1900),

                netzbezug_in_w                        => $e[2],
                solarakku_zuschuss_in_w               => $e[3],
                solarerzeugung_in_w                   => $e[4],
                stromverbrauch_in_w                   => $e[5],
                solarakku_ladestand_in_promille       => $e[6],
                l1_strom_ma                           => $e[7],
                l2_strom_ma                           => $e[8],
                l3_strom_ma                           => $e[9],
                gib_anteil_pv1_in_prozent             => $e[10],
                ersatzstrom_ist_aktiv                 => $e[11] ? 1 : 0,
                gesamt_energiemenge_in_wh             => $e[1] eq 'e2' ? 0 : $e[12],

                l1_solarstrom_ma                      => ($e[1] eq 'e2' || $e[1] eq 'e3') ? 0 : $e[13],
                l2_solarstrom_ma                      => ($e[1] eq 'e2' || $e[1] eq 'e3') ? 0 : $e[14],
                l3_solarstrom_ma                      => ($e[1] eq 'e2' || $e[1] eq 'e3') ? 0 : $e[15],

                stunden_solarstrahlung                => $w[0],
                tages_solarstrahlung                  => $w[1],
                zeitpunkt_sonnenuntergang             => $w[2],

                waermepumpen_zuluft_temperatur        => $t[0],
                waermepumpen_zuluft_luftfeuchtigkeit  => $t[1],
                waermepumpen_abluft_temperatur        => $t[2],
                waermepumpen_abluft_luftfeuchtigkeit  => $t[3],

                heizungsunterstuetzung_an             => $t[4],
                heizung_temperatur_differenz          => $t[5] ? $t[5] - 540 : undef,
                heizungs_temperatur_differenz_in_grad => $t[5] ? ($t[5] - 540) / 1.875 : undef,

                begleitheizung_an                     => undef,
                begleitheizung_leistung               => undef,
                wasser_wp_leistung                    => undef,

                auto_ladestatus                       => undef,
                auto_laden_ist_an                     => undef,
                auto_lastschutz                       => undef,
                aktuelle_auto_ladeleistung_in_w       => undef,
                genutzte_auto_ladeleistung_in_w       => undef,
                wasser_relay_ist_an                   => undef,
                wasser_lastschutz                     => undef,

                roller_ladestatus                     => undef,
                roller_laden_ist_an                   => undef,
                roller_lastschutz                     => undef,
                roller_benoetigte_ladeleistung_in_w   => undef,
                aktuelle_roller_ladeleistung_in_w     => undef,
                genutzte_roller_ladeleistung_in_w     => undef,
                heizung_relay_ist_an                  => undef,
                heiz_wp_verdichter_an                 => undef,
                heizstab_an                           => undef,
                heiz_wp_zwangspause                   => undef,
                heizung_lastschutz                    => undef,
                ladeverhalten_wintermodus             => undef,
            };

            if(scalar(@begleitheiz)) {
                $neu->{'begleitheizung_an'} = ($begleitheiz[2] eq 'on' ? 1 : 0);
                $neu->{'begleitheizung_leistung'} = $begleitheiz[3];
                $neu->{'wasser_wp_leistung'} = (exists($begleitheiz[4]) ? $begleitheiz[4] : 0);
            }

            if(scalar(@auto)) {
                $neu->{'auto_ladestatus'}                   = $auto[0];
                $neu->{'auto_laden_ist_an'}                 = ($auto[1] eq 'on' ? 1 : 0);
                $neu->{'auto_lastschutz'}                   = ($auto[2] eq 'on' ? 1 : 0);
                $neu->{'aktuelle_auto_ladeleistung_in_w'}   = $auto[3];
                $neu->{'genutzte_auto_ladeleistung_in_w'}   = $auto[4];
                $neu->{'wasser_relay_ist_an'}               = ($auto[6] eq 'on' ? 1 : 0);
                $neu->{'wasser_lastschutz'}                 = ($auto[7] eq 'on' ? 1 : 0);
            }

            if(scalar(@roller)) {
                $neu->{'roller_ladestatus'}                   = $roller[0];
                $neu->{'roller_laden_ist_an'}                 = ($roller[1] eq 'on' ? 1 : 0);
                $neu->{'roller_lastschutz'}                   = ($roller[2] eq 'on' ? 1 : 0);
                $neu->{'roller_benoetigte_ladeleistung_in_w'} = $roller[3];
                $neu->{'aktuelle_roller_ladeleistung_in_w'}   = $roller[4];
                $neu->{'genutzte_roller_ladeleistung_in_w'}   = $roller[5];
                $neu->{'heizung_relay_ist_an'}                = ($roller[6] eq 'on' ? 1 : 0);
                $neu->{'heizung_lastschutz'}                  = ($roller[7] eq 'on' ? 1 : 0);
                $neu->{'ladeverhalten_wintermodus'}           = ($roller[8] eq 'on' ? 1 : 0);
            }

            push(@$daten, $neu);
        }
        close($fh);
    }
    printf("\r%3.2f Mio zeilen\n", $i / 1000000);
    print "Sortiere...\n";
    $daten = [sort { $a->{zeitpunkt} <=> $b->{zeitpunkt} } @$daten];
    print "...Fertig\n";
    if($fehler) {
        warn "ACHTUNG: $fehler Fehler!\n";
        #warn $last_error_line;

    }
    _ermittle_zustaende($daten);
    return $daten;
}

# --- Zustandserkennung fuer Heiz-WP und Heizstab -----------------------------
# Spiegelt monats_uebersicht_verdichter_heizstab.py. Beide Groessen haben keinen
# Messpunkt; sie werden aus Abluft, Vorlauf-DeltaT und L2 hergeleitet.
#
# Regel 1 Verdichter laeuft: Abluft <= Monatsschwelle und Abluft != 0.
# Regel 2 Zwangspause: Abluft springt innerhalb von SPRUNG_MIN Minuten um
#   mindestens SPRUNG_K ueber die Monatsschwelle und bleibt dort PAUSE_MIN
#   Minuten. Geraetezustand, die Steuerung sieht ihn nicht.
# Regel 3 Heizstab: Vorlauf-DeltaT steigt um DT_ANSTIEG_K innerhalb von
#   DT_FENSTER_MIN Minuten und L2 liegt ueber L2_GRUNDLAST.
#
# Zeitfenster ueber zeitpunkt, nicht ueber Zeilenindex: der Messabstand ist
# nicht konstant (19 % der Zeilen weichen vom 60-s-Raster ab).
use constant {
    ZW_MONATSSCHWELLE => { 1 => 9.00, 2 => 8.50, 3 => 8.80, 4 => 9.60, 5 => 10.30,
                           6 => 10.82, 7 => 11.34, 8 => 11.86, 9 => 12.38,
                           10 => 12.90, 11 => 11.00, 12 => 10.00 },
    ZW_SPRUNG_K       => 3.0,
    ZW_SPRUNG_MIN     => 2,
    ZW_PAUSE_MIN      => 3,
    ZW_PAUSE_MAX_MIN  => 120,
    ZW_DT_ANSTIEG_K   => 1.6,
    ZW_DT_FENSTER_MIN => 20,
    ZW_L2_GRUNDLAST   => 800.0,
    ZW_SPANNUNG_V     => 230,
    ZW_START          => '2026-12-01',  # frueherer Bestand nicht auswertbar
};

sub _zw_schwelle {
    my ($zeitpunkt) = @_;
    my @t = gmtime($zeitpunkt);
    # Monat aus dem lokalen Datum waere genauer; die Schwelle ist eine
    # Monatsgroesse, eine Stunde Versatz aendert sie nicht.
    return ZW_MONATSSCHWELLE->{$t[4] + 1};
}

sub _zw_l2_w {
    my ($zeile) = @_;
    my $ma = ($zeile->{l2_strom_ma} // 0) + ($zeile->{l2_solarstrom_ma} // 0);
    return $ma / 1000 * ZW_SPANNUNG_V;
}

sub _ermittle_zustaende {
    my ($daten) = @_;
    my @z = grep { defined $_->{waermepumpen_abluft_temperatur} } @$daten;
    my $anzahl = scalar(@z);
    return if(!$anzahl);

    # Abluft 0 = Sensor ohne Wert, nicht 0 Grad
    my @abluft = map {
        my $v = $_->{waermepumpen_abluft_temperatur};
        ($v == 0 ? undef : $v)
    } @z;
    my @schwelle = map { _zw_schwelle($_->{zeitpunkt}) } @z;
    my @delta = map { $_->{heizungs_temperatur_differenz_in_grad} } @z;
    my @l2 = map { _zw_l2_w($_) } @z;

    # Regel 1
    my @verdichter = map {
        (defined($abluft[$_]) && $abluft[$_] <= $schwelle[$_]) ? 1 : 0
    } (0 .. $anzahl - 1);

    # Regel 2: Sprung ueber die Schwelle mit anschliessendem Halten
    my @pause = (0) x $anzahl;
    my $i = 0;
    while($i < $anzahl) {
        if(
            !defined($abluft[$i])
            || $abluft[$i] <= $schwelle[$i]
        ) {
            $i++;
            next;
        }
        # Referenz: Minimum der letzten ZW_SPRUNG_MIN Minuten vor dem Sprung
        my ($minimum, $gefunden) = (undef, 0);
        my $j = $i - 1;
        while($j >= 0 && $z[$i]{zeitpunkt} - $z[$j]{zeitpunkt} <= ZW_SPRUNG_MIN * 60) {
            if(defined($abluft[$j]) && (!$gefunden || $abluft[$j] < $minimum)) {
                $minimum = $abluft[$j];
                $gefunden = 1;
            }
            $j--;
        }
        if(!$gefunden || $abluft[$i] - $minimum < ZW_SPRUNG_K) {
            $i++;
            next;
        }
        # Halten oberhalb pruefen
        my ($ende, $haelt) = ($i, 1);
        while(
            $ende < $anzahl
            && $z[$ende]{zeitpunkt} - $z[$i]{zeitpunkt} <= ZW_PAUSE_MIN * 60
        ) {
            if(!defined($abluft[$ende]) || $abluft[$ende] <= $schwelle[$ende]) {
                $haelt = 0;
                last;
            }
            $ende++;
        }
        if(!$haelt) {
            $i++;
            next;
        }
        # Block ab dem Sprung bis zum Rueckfall unter die Schwelle markieren.
        # Obergrenze ZW_PAUSE_MAX_MIN: eine Zwangspause ist ein Geraeteereignis
        # von Minuten. Ohne Grenze markiert ein dauerhaft ueber der Schwelle
        # liegender Sensor (November 2025: Abluft 19-28 Grad) einen Block von
        # 604 Stunden.
        my $block = $i;
        while(
            $block < $anzahl
            && defined($abluft[$block])
            && $abluft[$block] > $schwelle[$block]
            && $z[$block]{zeitpunkt} - $z[$i]{zeitpunkt} <= ZW_PAUSE_MAX_MIN * 60
        ) {
            $pause[$block] = 1;
            $block++;
        }
        $i = ($block > $i ? $block : $i + 1);
    }

    # Regel 3: DeltaT-Anstieg ueber DT_FENSTER_MIN Minuten, L2 ueber Grundlast.
    # Referenzwert ist die letzte Messung, die mindestens DT_FENSTER_MIN Minuten
    # zurueckliegt (nicht genau 20 min: bei Luecken gibt es keinen exakten Wert).
    my @heizstab = (0) x $anzahl;
    my $k = 0;
    for my $j (0 .. $anzahl - 1) {
        while(
            $k < $j
            && $z[$j]{zeitpunkt} - $z[$k + 1]{zeitpunkt} >= ZW_DT_FENSTER_MIN * 60
        ) {
            $k++;
        }
        next if(!defined($delta[$j]) || !defined($delta[$k]));
        # DeltaT ist auf 0.533 K quantisiert ((raw-540)/1.875); 1.6 K sind genau
        # drei Stufen. Ohne Rundung ergibt die Subtraktion 1.5999999 und faellt
        # knapp unter die Schwelle.
        my $anstieg = sprintf('%.3f', $delta[$j] - $delta[$k]);
        if(
            $anstieg >= ZW_DT_ANSTIEG_K
            && $l2[$j] >= ZW_L2_GRUNDLAST
        ) {
            $heizstab[$j] = 1;
        }
    }

    for my $n (0 .. $anzahl - 1) {
        $z[$n]{heiz_wp_verdichter_an} = $verdichter[$n];
        $z[$n]{heizstab_an}          = $heizstab[$n];
        $z[$n]{heiz_wp_zwangspause}  = $pause[$n];
    }
    printf("\nZustaende ermittelt: %d Zeilen, Verdichter %d, Heizstab %d, Zwangspause %d\n",
        $anzahl,
        scalar(grep { $_ } @verdichter),
        scalar(grep { $_ } @heizstab),
        scalar(grep { $_ } @pause),
    );
}
my $daten = _hole_daten();
open(my $log_fh, '>', 'solar.csv') or die $!;
my @header = sort(keys(%{$daten->[0]}));
print $log_fh join(',', @header) . "\n";
foreach my $e (@$daten) {
    my $line = '';
    foreach my $key (@header) {
        $line .= (defined($e->{$key}) ? $e->{$key} : '') . ",";
    }
    print $log_fh $line . "\n";
}
