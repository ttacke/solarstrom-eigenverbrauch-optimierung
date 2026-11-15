#pragma once
#include "alarm.h"

namespace Local {
	enum Phase {
		AUS,
		AUFGANG,
		NACHLAUF
	};

	struct Fenster {
		unsigned long beginn_sekunde;
		unsigned long aufgang_sekunden;
		unsigned long nachlauf_sekunden;
		unsigned char ziel_helligkeit;
	};

	struct Zeitlage {
		Phase phase;
		unsigned int promille;
		unsigned char ziel_helligkeit;
	};

	inline Fenster waehle_fenster(const Alarm& alarm) {
		Fenster fenster;
		fenster.beginn_sekunde = (unsigned long) alarm.start_stunde * 3600UL
			+ (unsigned long) alarm.start_minute * 60UL;
		fenster.aufgang_sekunden = (unsigned long) alarm.aufgang_minuten * 60UL;
		fenster.nachlauf_sekunden = (unsigned long) alarm.nachlauf_minuten * 60UL;
		fenster.ziel_helligkeit = alarm.ziel_helligkeit;
		return fenster;
	}

	// 0 = Sonntag ... 6 = Samstag. Wochenende ist Samstag und Sonntag.
	inline const Alarm& waehle_alarm(const Alarm& werktags, const Alarm& wochenende, int wochentag) {
		if(wochentag == 0 || wochentag == 6) {
			return wochenende;
		}
		return werktags;
	}

	inline Zeitlage bestimme_zeitlage(const Fenster& fenster, unsigned long sekunden_seit_mitternacht) {
		Zeitlage lage;
		lage.phase = AUS;
		lage.promille = 0;
		lage.ziel_helligkeit = fenster.ziel_helligkeit;

		if(sekunden_seit_mitternacht < fenster.beginn_sekunde) {
			return lage;
		}

		unsigned long verstrichen = sekunden_seit_mitternacht - fenster.beginn_sekunde;
		if(verstrichen < fenster.aufgang_sekunden) {
			lage.phase = AUFGANG;
			lage.promille = (unsigned int) ((verstrichen * 1000UL) / fenster.aufgang_sekunden);
			return lage;
		}

		verstrichen -= fenster.aufgang_sekunden;
		if(verstrichen < fenster.nachlauf_sekunden) {
			lage.phase = NACHLAUF;
			lage.promille = 1000;
			return lage;
		}

		return lage;
	}
}
