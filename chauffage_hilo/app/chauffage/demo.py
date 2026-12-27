"""Maison imaginaire pour essayer sans rien brancher (DEMO=1) et pour les tests.

Même interface que ClientHA ; une vraie petite physique (plinthes, pertes, météo d'hiver), et des défis Hilo simulés.
"""
from __future__ import annotations

import math
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

PIECES = {   # climate : nom, température, °C/h par kW, pertes/h, kW
    "salon": ("Salon", 19.5, 0.9, 0.05, 3.0), "cuisine": ("Cuisine", 19.5, 1.2, 0.05, 2.0),
    "chambre": ("Chambre", 17.5, 1.5, 0.05, 1.5), "chambre_d_amis": ("Chambre d'amis", 17.0, 1.5, 0.06, 1.5),
    "salle_de_bain": ("Salle de bain", 20.0, 2.0, 0.07, 0.75),
}


class MaisonDemo:
    demo = True

    def __init__(self, debut: datetime | None = None, exterieur: float = -14.0, vitesse: float = 1.0, defis: bool = True):
        self.fuseau = ZoneInfo("America/Toronto")
        self.t = debut or datetime.now(self.fuseau)
        self._reel, self._t0, self.vitesse = time.monotonic(), self.t, vitesse
        self.ext_base = exterieur
        self.temp = {k: v[1] for k, v in PIECES.items()}
        self.consigne = {k: 17.0 for k in PIECES}
        self.kw = {k: 0.0 for k in PIECES}
        self.commandes: list[tuple[datetime, str, float]] = []
        self.avis: list[tuple[str, str]] = []
        self.personnes = {"person.demo": "home"}
        self.defi_debut = None
        if defis:
            j = self.t.replace(hour=16, minute=0, second=0, microsecond=0)
            self.defi_debut = j if self.t < j - timedelta(hours=3) else j + timedelta(days=1)
        self.thermostats, self.notification = frozenset(), None
        self.panne = False

    def autoriser(self, cfg: dict) -> None:
        self.thermostats = frozenset(p["climate"] for p in cfg["pieces"])
        self.notification = cfg["notification"]

    def exterieur(self, t: datetime) -> float:
        return round(self.ext_base + 4 * math.sin((t.hour + t.minute / 60 - 9) / 24 * 2 * math.pi), 1)

    def maintenant(self) -> datetime:
        """Avance la maison jusqu'à l'heure réelle (× vitesse) ; en test (vitesse 0), le temps n'avance qu'avec avancer()."""
        if self.vitesse:
            self.avancer((self._t0 + timedelta(seconds=(time.monotonic() - self._reel) * self.vitesse) - self.t).total_seconds())
        return self.t

    def avancer(self, secondes: float) -> None:
        while secondes > 1e-6:
            pas = min(60.0, secondes)
            for k, (_, _, chauffe, pertes, kw) in PIECES.items():
                self.kw[k] = kw * min(1.0, max(0.0, (self.consigne[k] - self.temp[k]) * 1.5 + 0.35))
                if self.consigne[k] - self.temp[k] < -0.2:
                    self.kw[k] = 0.0
                self.temp[k] += pas / 3600 * (chauffe * self.kw[k] - pertes * (self.temp[k] - self.exterieur(self.t)) + 0.05)
            self.t += timedelta(seconds=pas)
            secondes -= pas

    def _phases(self) -> dict | None:
        d = self.defi_debut
        if not d or self.t > d + timedelta(hours=5):
            return None
        return {"appreciation_start": d - timedelta(hours=3), "appreciation_end": d - timedelta(hours=2),
                "preheat_start": d - timedelta(hours=2), "preheat_end": d, "reduction_start": d,
                "reduction_end": d + timedelta(hours=4), "recovery_start": d + timedelta(hours=4), "recovery_end": d + timedelta(minutes=290)}

    async def etats(self) -> dict[str, dict]:
        if self.panne:
            from .ha import ErreurHA
            raise ErreurHA("Home Assistant injoignable (démo)")
        self.maintenant()
        e = {}
        for k, (nom, *_) in PIECES.items():
            e[f"climate.{k}"] = {"entity_id": f"climate.{k}", "state": "heat", "attributes": {
                "friendly_name": nom, "current_temperature": round(self.temp[k] * 2) / 2, "temperature": self.consigne[k],
                "hvac_action": "heating" if self.kw[k] > 0.05 else "idle"}}
            e[f"sensor.{k}_power"] = {"entity_id": f"sensor.{k}_power", "state": str(round(self.kw[k] * 1000)),
                                      "attributes": {"unit_of_measurement": "W", "friendly_name": f"{nom} Power"}}
        e["weather.maison"] = {"entity_id": "weather.maison", "state": "snowy",
                               "attributes": {"temperature": self.exterieur(self.t), "friendly_name": "Météo"}}
        ph, etat = self._phases(), "off"
        if ph:
            etat = next((s for s, a, b in (("appreciation", "appreciation_start", "appreciation_end"), ("pre_heat", "preheat_start", "preheat_end"),
                                          ("reduction", "reduction_start", "reduction_end"), ("recovery", "recovery_start", "recovery_end"))
                         if ph[a] <= self.t < ph[b]), "completed" if self.t >= ph["recovery_end"] else "scheduled")
        e["sensor.defi_hilo"] = {"entity_id": "sensor.defi_hilo", "state": etat, "attributes": {"friendly_name": "Défi Hilo", "next_events": [
            {"event_id": 1, "participating": True, "reward": 0.0, "phases": {k: v.isoformat() for k, v in ph.items()}}] if ph else []}}
        e["sensor.meter00_power"] = {"entity_id": "sensor.meter00_power", "state": str(round(sum(self.kw.values()) * 1000 + 350)),
                                     "attributes": {"unit_of_measurement": "W", "friendly_name": "Meter00 Power"}}
        for p, s in self.personnes.items():
            e[p] = {"entity_id": p, "state": s, "attributes": {"friendly_name": "Démo"}}
        return e

    async def reglages_ha(self) -> dict:
        return {"time_zone": "America/Toronto", "version": "démo"}

    async def services_notify(self) -> list[str]:
        return ["notify.mobile_app_telephone"]

    async def previsions(self, entite: str) -> list[tuple[float, float]]:
        t0 = self.t.replace(minute=0, second=0, microsecond=0)
        return [((t0 + timedelta(hours=h)).timestamp(), self.exterieur(t0 + timedelta(hours=h))) for h in range(48)]

    async def regler(self, thermostat: str, consigne: float) -> None:
        if thermostat not in self.thermostats:
            raise RuntimeError(f"refusé : {thermostat}")
        self.consigne[thermostat.split(".", 1)[1]] = consigne
        self.commandes.append((self.t, thermostat, consigne))

    async def notifier(self, titre: str, message: str) -> None:
        self.avis.append((titre, message))

    async def ecouter_phrases(self, phrases, recevoir) -> None:
        import asyncio
        await asyncio.Event().wait()

    async def fermer(self) -> None:
        return None
