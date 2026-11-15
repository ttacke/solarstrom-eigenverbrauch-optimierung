#pragma once
#include <time.h>
#include <sys/time.h>
#include <lwip/apps/sntp.h>

namespace Local {
	class Zeit {
	public:
		static const unsigned long sync_wartezeit_sekunden = 20UL;

		const char* tz = "CET-1CEST,M3.5.0,M10.5.0/3";

		// Das Datum, zu dem zuletzt erfolgreich synchronisiert wurde.
		long letzter_sync_tag;

		Zeit(): letzter_sync_tag(-1) {
		}

		// configTime(const char*, ...) ist die POSIX-Variante und ruft intern
		// setTZ() auf. Die Alt-API configTime(int, int, ...) setzt stattdessen
		// einen festen Offset ohne Sommerzeit und überschreibt damit die Zone.
		void konfiguriere_zeitzone() {
			configTime(tz, "pool.ntp.org", "time.nist.gov");
		}

		bool ist_gestellt() {
			return time(nullptr) > 1700000000;
		}

		// Synchronisiert, wenn noch nie erfolgreich synchronisiert wurde
		// (also auch direkt nach jedem Start) oder wenn der lokale Kalendertag
		// ein anderer ist als beim letzten Erfolg. Damit läuft der Sync genau
		// einmal um Mitternacht, ausgelöst vom Datumswechsel, nicht von einem
		// Intervall-Zähler.
		bool sync_faellig() {
			if(!ist_gestellt()) {
				return true;
			}
			return _heutiger_tag() != letzter_sync_tag;
		}

		// Nachweis über die Erreichbarkeit des SNTP-Servers. Ein Vergleich von
		// time() vorher/nachher taugt nicht: time() ist eine laufende Uhr und
		// ändert sich auch ohne Serverantwort.
		bool sync() {
			konfiguriere_zeitzone();

			unsigned long start = millis();
			while((millis() - start) < sync_wartezeit_sekunden * 1000UL) {
				if(ist_gestellt() && sntp_getreachability(0) != 0) {
					letzter_sync_tag = _heutiger_tag();
					Serial.println("Zeit gestellt: " + _formatiert());
					return true;
				}
				delay(250);
			}

			Serial.println("Zeitsync fehlgeschlagen");
			return false;
		}

		unsigned long sekunden_seit_mitternacht() {
			time_t jetzt = time(nullptr);
			struct tm lokal;
			localtime_r(&jetzt, &lokal);
			return (unsigned long) lokal.tm_hour * 3600UL
				+ (unsigned long) lokal.tm_min * 60UL
				+ (unsigned long) lokal.tm_sec;
		}

		// 0 = Sonntag ... 6 = Samstag
		int wochentag() {
			time_t jetzt = time(nullptr);
			struct tm lokal;
			localtime_r(&jetzt, &lokal);
			return lokal.tm_wday;
		}

	private:
		// Kalendertag als fortlaufende Zahl, damit der Vergleich ohne
		// Datumsarithmetik auskommt.
		long _heutiger_tag() {
			time_t jetzt = time(nullptr);
			struct tm lokal;
			localtime_r(&jetzt, &lokal);
			return ((lokal.tm_year + 1900L) * 12L + lokal.tm_mon) * 31L + lokal.tm_mday;
		}

		String _formatiert() {
			time_t jetzt = time(nullptr);
			struct tm lokal;
			localtime_r(&jetzt, &lokal);
			char puffer[40];
			snprintf(
				puffer,
				sizeof(puffer),
				"%04d-%02d-%02d %02d:%02d:%02d",
				lokal.tm_year + 1900, lokal.tm_mon + 1, lokal.tm_mday,
				lokal.tm_hour, lokal.tm_min, lokal.tm_sec
			);
			return String(puffer);
		}
	};
}
