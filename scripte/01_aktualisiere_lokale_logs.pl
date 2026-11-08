#!/usr/bin/perl
# Aktualisiert lokale Kopien der SD-Karten-Daten vom ESP8266.
#
# Monatslogs (anlage_log, verbraucher_automatisierung):
#   - Fehlende Monate werden heruntergeladen.
#   - Unvollstaendige abgeschlossene Monate werden neu heruntergeladen (mit Backup).
#   - Aktueller Monat wird immer neu heruntergeladen (mit Backup).
#
# Einzeldateien: werden immer ueberschrieben (kein Backup).
#
# Aufruf: cd /projekt/scripte && perl 01_aktualisiere_lokale_logs.pl [IP]

use strict;
use warnings;
use Time::Local;
use POSIX qw(strftime _exit WNOHANG);

# Laufendes Kind (wget/gzip) und dessen .part-Datei. Beides wird bei STRG+C
# abgeraeumt. system() ist dafuer unbrauchbar: Perl ignoriert SIGINT, solange
# system() laeuft, der Handler kommt erst nach dem Kind dran.
my $current_child;
my $current_temp;

sub _run_child {
    my (@cmd) = @_;
    my $pid = fork();
    if(!defined $pid) {
        return -1;
    }
    if(!$pid) {
        $SIG{$_} = 'DEFAULT' for qw(INT TERM HUP);
        exec(@cmd) or POSIX::_exit(127);
    }
    $current_child = $pid;
    # Kein blockierendes waitpid: Perl schiebt Signale auf, solange es in einem
    # langsamen Syscall haengt. Die WNOHANG-Schleife gibt dem Handler jede
    # Zehntelsekunde Gelegenheit, auch wenn das Kind nicht auf SIGINT reagiert.
    my $status;
    while(1) {
        my $reaped = waitpid($pid, WNOHANG);
        if($reaped == $pid) {
            $status = $?;
            last;
        }
        select(undef, undef, undef, 0.1);
    }
    $current_child = undef;
    return $status >> 8;
}

$SIG{INT} = $SIG{TERM} = $SIG{HUP} = sub {
    if($current_child) {
        kill('TERM', $current_child);
        waitpid($current_child, 0);
        $current_child = undef;
    }
    if($current_temp) {
        unlink($current_temp);
        print "\nAbgebrochen, unvollstaendige Datei entfernt: $current_temp\n";
    }
    exit 130;
};

my $SERVER_IP;
BEGIN {
    if(system("wget --version 1>/dev/null 2>&1") != 0) {
        print "Bitte das Tool 'wget' installieren\n";
        exit(1);
    }
    if(!eval { require Date::Calc; 1 }) {
        print "Bitte die Bibliothek 'Date::Calc' installieren\n";
        exit(1);
    }
    $SERVER_IP = '192.168.0.15';
    if($ARGV[0]) {
        $SERVER_IP = $ARGV[0];
    }
    print "Server-IP: $SERVER_IP\n";
}

my $SD_DIR = '../sd-karteninhalt';

sub _backup_file {
    my ($filename) = @_;
    my $source = "$SD_DIR/$filename";
    if(-f $source && (stat($source))[7] > 0) {
        my $time = time();
        `cp $source $source.bak.$time`;
    }
}

# wget-Optionen fuer den Download vom ESP:
#   --ignore-length  Der ESP kuendigt mehr Bytes an, als er sendet (gemessen
#                    2026-11-08: Content-Length 2350717, empfangen 2348813). wget
#                    bricht sonst mit "unexpected EOF" ab und laedt erneut. Mit
#                    --ignore-length liest wget bis zum Verbindungsende; der ESP
#                    schliesst die Verbindung selbst (kein keep-alive-Blockieren).
#   --tries=3        Zwei Wiederholungen, falls die Verbindung wirklich abreisst.
my @WGET_OPTIONEN = ('--tries=3', '--read-timeout=30', '--ignore-length');

# Laedt in eine .part-Datei und ersetzt das Ziel erst bei Erfolg. wget -O wuerde
# die Zieldatei schon vor dem Request truncaten: ein 404 loescht sonst den lokalen Stand.
# Rueckgabe: 1 = geladen, 0 = Fehler (Ziel unveraendert)
sub _download {
    my ($filename) = @_;
    my $target = "$SD_DIR/$filename";
    my $temp   = "$target.part";
    print "$filename...";
    $current_temp  = $temp;
    my $exit_code  = _run_child('wget', @WGET_OPTIONEN, "http://$SERVER_IP/download_file?name=$filename", '-O', $temp);
    $current_temp  = undef;
    if($exit_code != 0) {
        unlink($temp);
        print $exit_code == 8 ? "nicht vorhanden (404)\n" : "FEHLER\n";
        return 0;
    }
    if(!rename($temp, $target)) {
        unlink($temp);
        print "FEHLER (umbenennen)\n";
        return 0;
    }
    print "ok\n";
    return 1;
}

# Fuer Endpunkte, die nicht /download_file sind (daten.json). Gleiche Absicherung.
sub _download_url {
    my ($url, $target) = @_;
    my $temp = "$target.part";
    $current_temp = $temp;
    my $exit_code = _run_child('wget', @WGET_OPTIONEN, $url, '-O', $temp);
    $current_temp = undef;
    if($exit_code != 0) {
        unlink($temp);
        return 0;
    }
    if(!rename($temp, $target)) {
        unlink($temp);
        return 0;
    }
    return 1;
}

sub _finde_aeltesten_monat {
    my ($file_re) = @_;
    opendir(my $dh, $SD_DIR) or die "Kann $SD_DIR nicht oeffnen: $!\n";
    my @files = sort grep { /$file_re/ } readdir($dh);
    closedir($dh);
    return () unless @files;
    $files[0] =~ /(\d{4})-(\d{2})/;
    return ($1 + 0, $2 + 0);
}

sub _aktualisiere_monatslogs {
    my ($label, $name_tmpl, $file_re) = @_;

    print "\n=== $label ===\n";

    my @heute         = localtime();
    my $current_year  = $heute[5] + 1900;
    my $current_month = $heute[4] + 1;

    my ($start_year, $start_month) = _finde_aeltesten_monat($file_re);
    if(!$start_year) {
        print "Keine lokalen Dateien gefunden, lade nur aktuellen Monat.\n";
        ($start_year, $start_month) = ($current_year, $current_month);
    } else {
        printf("Aelteste Datei:  %04d-%02d\n", $start_year, $start_month);
        printf("Aktueller Monat: %04d-%02d\n\n", $current_year, $current_month);
    }

    my @fehlend  = ();
    my @unvollst = ();

    my ($y, $m) = ($start_year, $start_month);
    while($y < $current_year || ($y == $current_year && $m <= $current_month)) {
        my $filename = sprintf($name_tmpl, $y, $m);
        my $path     = "$SD_DIR/$filename";

        if(!-f $path || (stat($path))[7] == 0) {
            push(@fehlend, [$y, $m]);
        } elsif($y < $current_year || $m < $current_month) {
            my ($next_y, $next_m) = $m == 12 ? ($y + 1, 1) : ($y, $m + 1);
            my $cutoff_ts    = timelocal(0, 0, 0, 1, $next_m - 1, $next_y - 1900);
            my $actual_mtime = (stat($path))[9];
            if($actual_mtime < $cutoff_ts) {
                my $mtime_str = strftime('%Y-%m-%d', localtime($actual_mtime));
                my $days      = Date::Calc::Days_in_Month($y, $m);
                my $end_str   = sprintf('%04d-%02d-%02d', $y, $m, $days);
                push(@unvollst, [$y, $m, $mtime_str, $end_str]);
            }
        }

        ($y, $m) = (Date::Calc::Add_Delta_YM($y, $m, 1, 0, 1))[0, 1];
    }

    if(!@fehlend && !@unvollst) {
        print "Alle vergangenen Monate vorhanden und vollstaendig.\n";
    }
    if(@fehlend) {
        print "Fehlende Monate (" . scalar(@fehlend) . "):\n";
        printf("  %04d-%02d\n", $_->[0], $_->[1]) for @fehlend;
        print "\n";
    }
    if(@unvollst) {
        print "Unvollstaendige Monate (" . scalar(@unvollst) . ") - Dateidatum liegt vor Monatsende:\n";
        printf("  %04d-%02d  heruntergeladen: %s  Monatsende: %s\n",
            $_->[0], $_->[1], $_->[2], $_->[3]) for @unvollst;
        print "\n";
    }

    print "Starte Downloads...\n";
    for my $entry (@fehlend) {
        _download(sprintf($name_tmpl, $entry->[0], $entry->[1]));
    }
    for my $entry (@unvollst) {
        my $filename = sprintf($name_tmpl, $entry->[0], $entry->[1]);
        _backup_file($filename);
        _download($filename);
    }

    # Aktueller Monat wird immer neu geladen. Nur wenn er lokal fehlt oder leer ist,
    # hat der @fehlend-Zweig oben ihn bereits geholt (das war der doppelte Download).
    my $aktuell      = sprintf($name_tmpl, $current_year, $current_month);
    my $aktuell_datei = "$SD_DIR/$aktuell";
    if(-f $aktuell_datei && (stat($aktuell_datei))[7] > 0) {
        printf("Aktueller Monat: %s\n", $aktuell);
        _backup_file($aktuell);
        _download($aktuell);
    }
}

_aktualisiere_monatslogs(
    'anlage_log',
    'anlage_log-%04d-%02d.csv',
    qr/^anlage_log-\d{4}-\d{2}\.csv$/,
);

_aktualisiere_monatslogs(
    'verbraucher_automatisierung',
    'verbraucher_automatisierung-%04d-%02d.log',
    qr/^verbraucher_automatisierung-\d{4}-\d{2}\.log$/,
);

_aktualisiere_monatslogs(
    'schaltautomat',
    'schaltautomat-%4d-%02d.log',
    qr/^schaltautomat-\d{4}-\d{2}\.log$/,
);

# Einzeldateien: immer ueberschreiben, kein Backup. 404 ist hier der Normalfall,
# sobald die Firmware den Namen nicht mehr schreibt (RAM-Migration 2026-05, 7dc43de).
print "\n=== Einzeldateien ===\n";
my @einzeldateien = qw(
    system_status.csv
    heizung_relay.status
    wasser_relay.status
    roller_relay.zustand_seit
    roller.ladestatus
    roller_leistung.status
    roller_leistung.log
    auto_relay.zustand_seit
    auto.ladestatus
    auto_leistung.log
    verbrauch_leistung.log
    erzeugung_leistung.log
    frueh_laden_auto.status
    frueh_laden_roller.status
);
my @nicht_vorhanden = grep { !_download($_) } @einzeldateien;
if(@nicht_vorhanden) {
    print "\nNicht abrufbar (404):\n";
    print "  $_\n" for @nicht_vorhanden;
}

my $wetter_ym = strftime('%Y-%m', localtime());
my @wetterdateien = (
    "dach1_wettervorhersage_$wetter_ym.json",
    "dach2_wettervorhersage_$wetter_ym.json",
    "wetter_stundenvorhersage_$wetter_ym.csv",
    "wetter_tagesvorhersage_$wetter_ym.csv",
);
my @wetter_nicht_vorhanden = grep { !_download($_) } @wetterdateien;
if(@wetter_nicht_vorhanden) {
    print "\nNicht abrufbar (404):\n";
    print "  $_\n" for @wetter_nicht_vorhanden;
}

# daten.json hat eine andere URL als die uebrigen Dateien
print "daten.json...";
if(_download_url("http://$SERVER_IP/daten.json", "$SD_DIR/daten.json")) {
    print "ok\n";
} else {
    print "FEHLER (alter Stand bleibt erhalten)\n";
}

# Backups komprimieren
print "\n=== Backups komprimieren ===\n";
my @backups = glob("$SD_DIR/*.bak.*");
if(@backups) {
    for my $bak (@backups) {
        next if $bak =~ /\.gz$/;
        print "$bak...";
        if(_run_child("gzip", $bak) == 0) {
            print "ok\n";
        } else {
            print "FEHLER\n";
        }
    }
} else {
    print "Keine Backups gefunden.\n";
}
