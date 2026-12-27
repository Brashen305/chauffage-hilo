"""Accès à Home Assistant. Lecture libre ; écriture sur une liste blanche très courte :

  - climate.set_temperature, seulement sur les thermostats choisis dans la configuration ;
  - l'avis au téléphone choisi (notify.…).
weather.get_forecasts ne fait que lire. Tout le reste (chauffe-eau, interrupteurs, serrures…) est refusé ici.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

import aiohttp

log = logging.getLogger("chauffage.ha")


class ErreurHA(RuntimeError):
    pass


class ClientHA:
    demo = False

    def __init__(self, url: str, jeton: str):
        if not jeton:
            raise ErreurHA("Aucun jeton Home Assistant (HA_TOKEN)")
        self.url, self._jeton = url.rstrip("/"), jeton
        self.thermostats: frozenset[str] = frozenset()
        self.notification: str | None = None
        self._s: aiohttp.ClientSession | None = None

    def autoriser(self, cfg: dict) -> None:
        self.thermostats = frozenset(p["climate"] for p in cfg["pieces"])
        self.notification = cfg["notification"]

    def _session(self) -> aiohttp.ClientSession:
        if self._s is None or self._s.closed:
            self._s = aiohttp.ClientSession(headers={"Authorization": f"Bearer {self._jeton}"},
                                            timeout=aiohttp.ClientTimeout(total=20, connect=5))
        return self._s

    async def _appel(self, methode: str, chemin: str, corps: dict | None = None):
        try:
            async with self._session().request(methode, self.url + chemin, json=corps) as r:
                if r.status in (401, 403):
                    raise ErreurHA("Jeton refusé par Home Assistant : en créer un nouveau")
                if r.status >= 400:
                    raise ErreurHA(f"Home Assistant a refusé ({r.status}) : {(await r.text())[:120]}")
                return await r.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            raise ErreurHA(f"Home Assistant injoignable ({e.__class__.__name__})") from e

    async def etats(self) -> dict[str, dict]:
        return {e["entity_id"]: e for e in await self._appel("GET", "/api/states")}

    async def reglages_ha(self) -> dict:
        return await self._appel("GET", "/api/config")

    async def services_notify(self) -> list[str]:
        for d in await self._appel("GET", "/api/services"):
            if d["domain"] == "notify":
                return sorted(f"notify.{s}" for s in d["services"] if s not in ("send_message", "persistent_notification", "notify"))
        return []

    async def previsions(self, entite: str) -> list[tuple[float, float]]:
        if not entite.startswith("weather."):
            return []
        r = await self._appel("POST", "/api/services/weather/get_forecasts?return_response", {"entity_id": entite, "type": "hourly"})
        res = []
        for p in ((r.get("service_response") or {}).get(entite) or {}).get("forecast") or []:
            try:
                res.append((datetime.fromisoformat(p["datetime"]).timestamp(), float(p["temperature"])))
            except (KeyError, TypeError, ValueError):
                continue
        return res

    async def regler(self, thermostat: str, consigne: float) -> None:
        if thermostat not in self.thermostats:
            raise ErreurHA(f"Écriture refusée : {thermostat} n'est pas dans la configuration")
        if not 5 <= consigne <= 28:
            raise ErreurHA(f"Écriture refusée : {consigne} °C hors limites")
        await self._appel("POST", "/api/services/climate/set_temperature", {"entity_id": thermostat, "temperature": consigne})

    async def notifier(self, titre: str, message: str) -> None:
        if not self.notification:
            return
        await self._appel("POST", "/api/services/notify/" + self.notification.split(".", 1)[1], {"title": titre, "message": message})

    async def ecouter_phrases(self, phrases: list[str], recevoir) -> None:
        """Commandes vocales : Home Assistant (Assist) reconnaît nos phrases et nous prévient aussitôt.
        Aucun fichier à modifier dans Home Assistant. Reste connecté jusqu'à la coupure, puis rend la main."""
        ws_url = self.url.replace("http", "ws", 1) + ("/websocket" if self.url.endswith("/core") else "/api/websocket")
        async with self._session().ws_connect(ws_url, heartbeat=30, timeout=aiohttp.ClientWSTimeout(ws_close=10)) as ws:
            await ws.receive_json(timeout=10)
            await ws.send_json({"type": "auth", "access_token": self._jeton})
            if (await ws.receive_json(timeout=10)).get("type") != "auth_ok":
                raise ErreurHA("Jeton refusé (commandes vocales)")
            await ws.send_json({"id": 1, "type": "subscribe_trigger", "trigger": {"platform": "conversation", "command": phrases}})
            async for msg in ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    break
                m = json.loads(msg.data)
                if m.get("type") == "result" and not m.get("success"):
                    raise ErreurHA(f"Commandes vocales refusées : {(m.get('error') or {}).get('message')}")
                if m.get("type") == "result":
                    log.info("Commandes vocales prêtes (%d phrases)", len(phrases))
                if m.get("type") == "event":
                    d = ((m.get("event") or {}).get("variables") or {}).get("trigger") or {}
                    await recevoir(d.get("sentence") or "", d.get("slots") or {})

    async def fermer(self) -> None:
        if self._s:
            await self._s.close()
