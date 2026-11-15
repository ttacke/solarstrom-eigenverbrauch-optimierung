#pragma once
#include <ESP8266WiFi.h>
#include <WiFiUdp.h>
#include <cstdio>

namespace Local {
	class Lampe {
	public:
		static const unsigned int port = 38899;

		WiFiUDP udp;
		IPAddress ip;
		bool bereit;

		bool ip_gueltig;

		Lampe(const char* ip): ip(), bereit(false), ip_gueltig(false) {
			ip_gueltig = this->ip.fromString(ip);
			if(!ip_gueltig) {
				Serial.println("Lampen-IP ungueltig: " + (String) ip);
			}
		}

		bool begin() {
			if(!ip_gueltig) {
				return false;
			}
			bereit = udp.begin(2390);
			if(!bereit) {
				Serial.println("UDP-Socket konnte nicht geoeffnet werden");
			}
			return bereit;
		}

		void farbe(unsigned char r, unsigned char g, unsigned char b, unsigned char dimming) {
			char json[128];
			snprintf(
				json,
				sizeof(json),
				"{\"method\":\"setPilot\",\"params\":{\"state\":true,\"r\":%u,\"g\":%u,\"b\":%u,\"dimming\":%u}}",
				r, g, b, dimming
			);
			_sende(json);
		}

		void aus() {
			_sende("{\"method\":\"setState\",\"params\":{\"state\":false}}");
		}

	private:
		void _sende(const char* json) {
			_verwerfe_antworten();
			if(!bereit) {
				bereit = udp.begin(2390);
				if(!bereit) {
					return;
				}
			}
			udp.beginPacket(ip, port);
			udp.write(json);
			udp.endPacket();
		}

		// Die Lampe antwortet auf setPilot/setState. Ohne Lesen bleiben die
		// Empfangspuffer belegt, deshalb hier konsequent verwerfen.
		void _verwerfe_antworten() {
			while(udp.parsePacket() > 0) {
				unsigned char senke[64];
				while(udp.available() > 0) {
					udp.read(senke, sizeof(senke));
				}
			}
		}
	};
}
