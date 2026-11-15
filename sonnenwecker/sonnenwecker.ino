#include "config.h"
#include "wlan.h"
#include "zeit.h"
#include "lampe.h"
#include "sonnenaufgang.h"
#include "zeitplan.h"

Local::Config cfg;
Local::Wlan wlan(cfg.wlan_ssid, cfg.wlan_pwd);
Local::Zeit zeit;
Local::Lampe lampe(cfg.lampe_ip);

const unsigned long schritt_intervall_ms = 2000;
const unsigned long wiederholung_intervall_ms = 60000;
const unsigned long ausschalt_wiederholungen = 4;
const unsigned long ausschalt_abstand_ms = 3000;

Local::Phase letzte_phase = Local::AUS;
Local::Farbe letzte_farbe = {0, 0, 0, 0};
bool farbe_gesendet = false;
unsigned long letzter_schritt = 0;

// Ausschalten wird mehrfach gesendet: UDP ist verlustbehaftet und ein
// einzelnes verlorenes Paket bedeutet sonst Dauerlicht bis zum Folgetag.
bool ausschalten_laeuft = false;
unsigned long ausschalt_versuche = 0;
unsigned long letzter_ausschalt_versuch = 0;

void starte_ausschalten(unsigned long jetzt_ms) {
	ausschalten_laeuft = true;
	ausschalt_versuche = 0;
	letzter_ausschalt_versuch = jetzt_ms;
	farbe_gesendet = false;
	letzte_phase = Local::AUS;
}

void pflege_ausschalten(unsigned long jetzt_ms) {
	if(!ausschalten_laeuft) {
		return;
	}
	if(ausschalt_versuche >= ausschalt_wiederholungen) {
		ausschalten_laeuft = false;
		return;
	}
	if(ausschalt_versuche == 0 || (jetzt_ms - letzter_ausschalt_versuch) >= ausschalt_abstand_ms) {
		lampe.aus();
		ausschalt_versuche++;
		letzter_ausschalt_versuch = jetzt_ms;
	}
}

void setup(void) {
	Serial.begin(cfg.log_baud);
	delay(1000);
	Serial.println("\nStart Sonnenwecker");

	if(!lampe.begin()) {
		Serial.println("Lampe nicht ansprechbar, versuche es spaeter erneut");
	}
	if(!wlan.verbinde(30000UL)) {
		Serial.println("Start ohne WLAN, versuche es im Betrieb erneut");
	}
	zeit.sync();

	// Nach einem Neustart ist der Lampenzustand unbekannt: ausschalten.
	Serial.println("Start: Lampe aus");
	starte_ausschalten(millis());
}

void loop(void) {
	unsigned long jetzt_ms = millis();
	wlan.pflegen(jetzt_ms);
	pflege_ausschalten(jetzt_ms);

	// Der Sync blockiert bis zu 20 s. Solange die Uhr nie gestellt wurde, ist er
	// zwingend; sonst nur ausserhalb des Fensters, damit der Aufgang nicht einfriert.
	if(!zeit.ist_gestellt()) {
		zeit.sync();
		delay(500);
		return;
	}

	const Local::Alarm& alarm = Local::waehle_alarm(cfg.werktags, cfg.wochenende, zeit.wochentag());
	Local::Fenster fenster = Local::waehle_fenster(alarm);
	Local::Zeitlage lage = Local::bestimme_zeitlage(fenster, zeit.sekunden_seit_mitternacht());

	if(lage.phase == Local::AUS && zeit.sync_faellig()) {
		zeit.sync();
	}

	if(lage.phase == Local::AUS) {
		if(letzte_phase != Local::AUS && !ausschalten_laeuft) {
			Serial.println("Wecker beendet, Lampe aus");
			starte_ausschalten(jetzt_ms);
		}
		delay(1000);
		return;
	}

	if(letzte_phase != lage.phase) {
		Serial.println(lage.phase == Local::AUFGANG ? "Sonnenaufgang startet" : "Sonnenaufgang beendet, Nachlauf");
		letzte_phase = lage.phase;
		farbe_gesendet = false;
		ausschalten_laeuft = false;
	}

	bool schritt_faellig = !farbe_gesendet || (jetzt_ms - letzter_schritt) >= schritt_intervall_ms;
	if(schritt_faellig) {
		Local::Farbe farbe = Local::berechne_farbe(lage.promille, lage.ziel_helligkeit);
		bool farbe_geaendert = !farbe_gesendet
			|| farbe.r != letzte_farbe.r
			|| farbe.g != letzte_farbe.g
			|| farbe.b != letzte_farbe.b
			|| farbe.dimming != letzte_farbe.dimming;
		bool wiederholung_faellig = (jetzt_ms - letzter_schritt) >= wiederholung_intervall_ms;

		if(farbe_geaendert || wiederholung_faellig) {
			lampe.farbe(farbe.r, farbe.g, farbe.b, farbe.dimming);
			letzte_farbe = farbe;
			farbe_gesendet = true;
			letzter_schritt = jetzt_ms;
		}
	}

	delay(100);
}
