#pragma once

namespace Local {
	struct Farbe {
		unsigned char r;
		unsigned char g;
		unsigned char b;
		unsigned char dimming;
	};

	inline unsigned char _interpoliere(unsigned int von, unsigned int bis, unsigned int promille) {
		return (unsigned char) (von + ((bis - von) * promille) / 1000);
	}

	// Verlauf aus wakeup.sh: vier Phasen, linear interpoliert.
	// promille: 0 = Beginn des Aufgangs, 1000 = maximale Helligkeit.
	inline Farbe berechne_farbe(unsigned int promille, unsigned char max_dimming) {
		unsigned int p = promille > 1000 ? 1000 : promille;
		unsigned int max_dim = max_dimming < 10 ? 10 : (max_dimming > 100 ? 100 : max_dimming);
		unsigned int dim_start = 10;
		unsigned int dim_phase2 = dim_start + ((max_dim - dim_start) * 20) / 100;
		unsigned int dim_phase3 = dim_start + ((max_dim - dim_start) * 65) / 100;

		Farbe farbe;
		if(p <= 250) {
			unsigned int sub = (p * 1000) / 250;
			farbe.r = _interpoliere(5, 255, sub);
			farbe.g = _interpoliere(0, 10, sub);
			farbe.b = 0;
			farbe.dimming = dim_start;
		} else if(p <= 550) {
			unsigned int sub = ((p - 250) * 1000) / 300;
			farbe.r = 255;
			farbe.g = _interpoliere(10, 110, sub);
			farbe.b = _interpoliere(0, 5, sub);
			farbe.dimming = _interpoliere(dim_start, dim_phase2, sub);
		} else if(p <= 800) {
			unsigned int sub = ((p - 550) * 1000) / 250;
			farbe.r = 255;
			farbe.g = _interpoliere(110, 190, sub);
			farbe.b = _interpoliere(5, 60, sub);
			farbe.dimming = _interpoliere(dim_phase2, dim_phase3, sub);
		} else {
			unsigned int sub = ((p - 800) * 1000) / 200;
			farbe.r = 255;
			farbe.g = _interpoliere(190, 240, sub);
			farbe.b = _interpoliere(60, 210, sub);
			farbe.dimming = _interpoliere(dim_phase3, max_dim, sub);
		}
		return farbe;
	}
}
