#pragma once
#include <ESP8266WiFi.h>

namespace Local {
	class Wlan {
	public:
		const char* ssid;
		const char* pwd;
		unsigned long letzter_versuch;
		unsigned long versuch_abstand_ms;

		Wlan(const char* ssid, const char* pwd): ssid(ssid), pwd(pwd), letzter_versuch(0), versuch_abstand_ms(10000UL) {
		}

		void begin() {
			Serial.println("WLAN " + (String) ssid);
			WiFi.mode(WIFI_STA);
			// persistent(false): keine Zugangsdaten in den Flash-Sektor schreiben,
			// sonst erzeugt jede Reconnect-Schleife Flash-Schreiblast.
			WiFi.persistent(false);
			WiFi.setAutoReconnect(true);
			WiFi.begin(ssid, pwd);
		}

		// Blockierend, nur im setup() verwendet.
		bool verbinde(unsigned long timeout_ms) {
			begin();
			unsigned long start = millis();
			while((millis() - start) < timeout_ms) {
				if(ist_verbunden()) {
					Serial.println("WLAN verbunden, IP " + WiFi.localIP().toString());
					return true;
				}
				delay(250);
			}
			Serial.println("WLAN nicht verbunden");
			return false;
		}

		bool ist_verbunden() {
			return WiFi.status() == WL_CONNECTED;
		}

		// Nicht blockierend. Das SDK versucht selbst weiter (setAutoReconnect),
		// hier wird nur dann ein eigener Anstoß gegeben, wenn es offensichtlich
		// nicht vorankommt. Der Abstand wächst bis 5 Minuten.
		void pflegen(unsigned long jetzt_ms) {
			if(ist_verbunden()) {
				letzter_versuch = 0;
				versuch_abstand_ms = 10000UL;
				return;
			}
			if(letzter_versuch == 0 || (jetzt_ms - letzter_versuch) >= versuch_abstand_ms) {
				Serial.println("WLAN getrennt, neuer Verbindungsversuch");
				WiFi.begin(ssid, pwd);
				letzter_versuch = jetzt_ms == 0 ? 1 : jetzt_ms;
				versuch_abstand_ms = versuch_abstand_ms * 2 > 300000UL ? 300000UL : versuch_abstand_ms * 2;
			}
		}
	};
}
