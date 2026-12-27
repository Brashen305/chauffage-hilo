"""Pages et API.

Trois portes d'entrée :
  - par Home Assistant (module, « ingress ») : déjà identifié par Home Assistant ;
  - en direct sur le port 8099 : mot de passe obligatoire ;
  - /invite/<code> : la chambre de l'invitée et rien d'autre, le temps de son séjour.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import logging
import time
from pathlib import Path

import segno
from aiohttp import web

from . import VERSION, config, moteur
from .appli import Application
from .ha import ErreurHA

log = logging.getLogger("chauffage.web")
WEB = Path(__file__).resolve().parent.parent / "web"
INGRESS_IP = "172.30.32.2"               # seule adresse d'où Home Assistant relaie ses pages
TEMOIN = "chauffage"
DUREE_S = 180 * 86400


class Serveur:
    def __init__(self, appli: Application, mot_de_passe: str = "", module_ha: bool = False):
        self.appli, self.mdp, self.module_ha = appli, mot_de_passe, module_ha
        self._echecs: dict[str, list[float]] = {}
        self.web = web.Application(middlewares=[self._garde], client_max_size=256 * 1024)
        r = self.web.router
        r.add_get("/", self.page)
        r.add_post("/connexion", self.connexion)
        r.add_get("/sante", self.sante)
        r.add_get("/api/etat", self.etat)
        r.add_get("/api/journal", self.journal)
        r.add_post("/api/action", self.action)
        r.add_get("/api/config", self.lire_config)
        r.add_put("/api/config", self.ecrire_config)
        r.add_get("/api/decouverte", self.decouverte)
        r.add_post("/api/proposer", self.proposer)
        r.add_get("/api/qr/{code}", self.qr)
        r.add_get("/invite/{code}", self.page_invite)
        r.add_get("/api/invite/{code}", self.etat_invite)
        r.add_post("/api/invite/{code}", self.action_invite)
        r.add_static("/web/", WEB)

    # ------------------------------------------------------------ accès
    def _par_ha(self, req: web.Request) -> bool:
        return self.module_ha and req.remote == INGRESS_IP

    def _signe(self, texte: str) -> str:
        return hmac.new(hashlib.sha256(b"chauffage:" + self.mdp.encode()).digest(), texte.encode(), "sha256").hexdigest()

    def _temoin_valide(self, req: web.Request) -> bool:
        fin, _, sig = req.cookies.get(TEMOIN, "").partition(".")
        return bool(self.mdp) and fin.isdigit() and int(fin) > time.time() and hmac.compare_digest(sig, self._signe(fin))

    def _admis(self, req: web.Request) -> bool:
        return self.appli.source.demo or self._par_ha(req) or self._temoin_valide(req)

    @web.middleware
    async def _garde(self, req: web.Request, handler):
        ch = req.path
        libre = ch in ("/", "/connexion", "/sante") or ch.startswith(("/web/", "/invite/", "/api/invite/"))
        if not libre and not self._admis(req):
            return web.json_response({"erreur": "Mot de passe requis"}, status=401)
        if req.method in ("POST", "PUT") and req.content_type != "application/json":
            return web.json_response({"erreur": "Format refusé"}, status=415)      # bloque aussi les formulaires d'autres sites
        try:
            rep = await handler(req)
        except (config.ErreurConfig, KeyError, TypeError, json.JSONDecodeError) as e:
            return web.json_response({"erreur": str(e) if isinstance(e, config.ErreurConfig) else "Demande illisible"}, status=400)
        except ErreurHA as e:
            return web.json_response({"erreur": str(e)}, status=502)
        rep.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})
        if not ch.startswith("/web/"):
            rep.headers["Cache-Control"] = "no-store"
        else:
            rep.headers["Cache-Control"] = "no-cache"
        return rep

    def _trop(self, req: web.Request) -> bool:
        """Dix essais ratés par quart d'heure et par adresse, au plus."""
        t = time.monotonic()
        l = self._echecs[req.remote or "?"] = [x for x in self._echecs.get(req.remote or "?", []) if t - x < 900]
        return len(l) >= 10

    def _rate(self, req: web.Request) -> None:
        self._echecs.setdefault(req.remote or "?", []).append(time.monotonic())

    async def page(self, req):
        return web.FileResponse(WEB / ("index.html" if self._admis(req) else "connexion.html"))

    async def connexion(self, req):
        if self._trop(req):
            return web.json_response({"erreur": "Trop d'essais : attendre 15 minutes"}, status=429)
        mdp = str((await req.json()).get("mot_de_passe") or "")
        if not self.mdp:
            return web.json_response({"erreur": "Aucun mot de passe n'est configuré : passer par Home Assistant"}, status=403)
        if not hmac.compare_digest(mdp.encode(), self.mdp.encode()):
            self._rate(req)
            return web.json_response({"erreur": "Mot de passe refusé"}, status=403)
        fin = str(int(time.time()) + DUREE_S)
        rep = web.json_response({"ok": True})
        rep.set_cookie(TEMOIN, f"{fin}.{self._signe(fin)}", max_age=DUREE_S, httponly=True, samesite="Strict", secure=req.secure)
        return rep

    async def sante(self, req):
        """Pour la surveillance : 200 si le dernier cycle a réussi il y a moins de 5 minutes."""
        ok = not self.appli.etat.get("erreur")
        return web.json_response({"ok": ok, "version": VERSION}, status=200 if ok else 503)

    # ------------------------------------------------------------ maison
    async def etat(self, req):
        return web.json_response({**self.appli.etat, "version": VERSION})

    async def journal(self, req):
        return web.json_response(self.appli.journal())

    async def action(self, req):
        dit = await self.appli.agir(await req.json())
        return web.json_response({"dit": dit, "etat": {**self.appli.etat, "version": VERSION}})

    async def lire_config(self, req):
        return web.json_response({"config": self.appli.cfg, "erreur": self.appli.erreur_config})

    async def ecrire_config(self, req):
        await self.appli.configurer(await req.json())
        return web.json_response({"config": self.appli.cfg})

    async def decouverte(self, req):
        await self.appli.cycle()
        d = self.appli.decouvrir()
        try:
            d["notifications"] = await self.appli.source.services_notify()
        except ErreurHA as e:                  # facultatif : ne bloque pas la configuration
            log.warning("Liste des avis au téléphone illisible : %s", e)
            d["notifications"] = []
        return web.json_response(d)

    async def proposer(self, req):
        d = await req.json()
        return web.json_response(config.proposer(d["pieces"], d.get("habitudes") or {}))

    async def qr(self, req):
        url = req.query.get("url", "")
        if not url.endswith("/invite/" + req.match_info["code"]):
            raise config.ErreurConfig("Lien inattendu")
        b = io.BytesIO()
        segno.make(url, error="m").save(b, kind="svg", scale=6, border=2)
        return web.Response(body=b.getvalue(), content_type="image/svg+xml")

    # ------------------------------------------------------------ invitée
    def _sejour(self, req) -> dict | None:
        """Le séjour de ce code, dès la veille de l'arrivée et jusqu'au départ."""
        if self._trop(req):
            return None
        t = self.appli.maintenant()
        for s in self.appli.cfg["sejours"]:
            if hmac.compare_digest(s["code"].encode(), req.match_info["code"].encode()):
                debut, fin = moteur.moment(s["arrivee"], t.tzinfo), moteur.moment(s["depart"], t.tzinfo)
                return s if debut.timestamp() - 86400 <= t.timestamp() < fin.timestamp() else None
        self._rate(req)
        return None

    async def page_invite(self, req):
        return web.FileResponse(WEB / "invite.html")

    def _vue_invite(self, s: dict) -> dict:
        p = next((x for x in self.appli.etat.get("pieces", []) if x["id"] == s["piece"]), None)
        mn, mx = self._plage(s)
        return {"nom": s["nom"], "piece": p and p["nom"], "temperature": p and p["temperature"], "consigne": p and (p["voulue"] or p["consigne"]),
                "min": mn, "max": mx, "depart": s["depart"], "defi": self.appli.etat.get("defi", {}).get("phase_dite"),
                "actif": self.appli.cfg["mode"] != "observation"}

    def _plage(self, s: dict) -> tuple[float, float]:
        p = self.appli.piece(s["piece"])
        return max(17.0, p["min"]), max(17.0, min(23.0, p["max"]))

    async def etat_invite(self, req):
        s = self._sejour(req)
        if not s:
            return web.json_response({"erreur": "Ce lien n'est pas actif."}, status=404)
        return web.json_response(self._vue_invite(s))

    async def action_invite(self, req):
        s = self._sejour(req)
        if not s:
            return web.json_response({"erreur": "Ce lien n'est pas actif."}, status=404)
        mn, mx = self._plage(s)
        v = config._temp((await req.json()).get("consigne"), "Consigne")
        dit = await self.appli.agir({"action": "piece", "piece": s["piece"], "consigne": min(mx, max(mn, v))}, s["nom"])
        return web.json_response({"dit": dit, **self._vue_invite(s)})
