#pragma once
#include "alarm.h"

namespace Local {
	class Config {
	public:
		const int log_baud = 9600;

		const char* wlan_ssid = "grueffeline_2g";
		const char* wlan_pwd = "[WLAN-PASSWORT]";

		const char* lampe_ip = "192.168.0.78";

		// start_stunde, start_minute, ziel_helligkeit in %, aufgang_minuten, nachlauf_minuten
		// Hinweis: Fenster, die ueber Mitternacht reichen (Start + Aufgang + Nachlauf
		// > 24:00), werden am Folgetag abgeschnitten. Die Logik rechnet mit Sekunden
		// seit Mitternacht.
		const Alarm werktags = {6, 0, 100, 30, 30};
		const Alarm wochenende = {7, 30, 100, 30, 15};
	};
}
