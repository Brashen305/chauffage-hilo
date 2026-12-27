"""Le cycle : lire Home Assistant, décider, commander, retenir. Une fois par minute."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, modele, moteur, voix
from .ha import ErreurHA

log = logging.getLogger("chauffage")
CYCLE_S = int(os.environ.get("CYCLE_S", "60"))
RELEVE_S = 300
DELAI_COMMANDE_S = 180         # le nuage Hilo met parfois une à deux minutes à refléter une consigne
APRES_DEFI_S = 900             # Hilo remet ses propres consignes après un défi : ce ne sont pas des réglages à la main
CONSERVATION_J = 400


def nombre(v) -> float | None:
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


class Application:
    def __init__(self, source, dossier: Path):
        self.source, self.dossier = source, Path(dossier)
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.fichier = self.dossier / "maison.yaml"
        self._memo_fichier = self.dossier / "etat.json"
        self.erreur_config: str | None = None
        try:
            self.cfg = config.charger(self.fichier)
        except config.ErreurConfig as e:             # fichier abîmé à la main : on ne pilote rien, on l'affiche
            self.cfg, self.erreur_config = config.valider(None), str(e)
        self.source.autoriser(self.cfg)
        self.memo = self._lire_memo()
        self.fuseau = ZoneInfo(os.environ.get("TZ") or "America/Toronto")
        self.base = sqlite3.connect(self.dossier / "releves.sqlite", check_same_thread=False)
        self.base.execute("CREATE TABLE IF NOT EXISTS releves (ts INTEGER, piece TEXT, temp REAL, consigne REAL, kw REAL, ext REAL, PRIMARY KEY (ts, piece))")
        self.base.execute("CREATE TABLE IF NOT EXISTS journal (ts INTEGER, texte TEXT)")
        self.modeles: dict[str, modele.Piece] = {}
        self.previsions: list[tuple[float, float]] = []
        self._previsions_le = self._modeles_le = self._releve_le = 0.0
        self.etat: dict = {"pieces": [], "erreur": "Démarrage…"}
        self.entites: dict[str, dict] = {}
        self._verrou = asyncio.Lock()
        self._defi_fini_le = 0.0
        self._indispo: dict[str, float] = {}
        self._dites: dict[str, float] = {}

    # ------------------------------------------------------------ mémoire
    def _lire_memo(self) -> dict:
        try:
            m = json.loads(self._memo_fichier.read_text(encoding="utf-8"))
            return m if isinstance(m, dict) else {}
        except (OSError, ValueError):
            return {}

    def _garder_memo(self) -> None:
        tmp = self._memo_fichier.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.memo, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self._memo_fichier)

    def noter(self, texte: str, t: datetime | None = None) -> None:
        log.info(texte)
        self.base.execute("INSERT INTO journal VALUES (?, ?)", (int((t or self.maintenant()).timestamp()), texte))
        self.base.commit()

    def maintenant(self) -> datetime:
        return self.source.maintenant().astimezone(self.fuseau) if self.source.demo else datetime.now(self.fuseau)

    # ------------------------------------------------------------ cycle
    async def cycle(self) -> None:
        async with self._verrou:
            await self._cycle()

    async def _cycle(self) -> None:
        try:
            self.entites = etats = await self.source.etats()
        except ErreurHA as e:
            self.etat = {**self.etat, "erreur": str(e)}
            return
        t = self.maintenant()
        ts = t.timestamp()
        cfg = self.cfg
        temps, obs, pretes = {}, {}, []
        for p in cfg["pieces"]:
            e = etats.get(p["climate"]) or {}
            a = e.get("attributes") or {}
            consigne, temp = nombre(a.get("temperature")), nombre(a.get("current_temperature"))
            if e.get("state") in (None, "unavailable", "unknown") or consigne is None:
                self._indispo.setdefault(p["id"], ts)
                continue
            self._indispo.pop(p["id"], None)
            obs[p["id"]] = consigne
            if temp is not None:
                temps[p["id"]] = temp
            pretes.append(p)
        ext = nombre(((etats.get(cfg["meteo"] or "") or {}).get("attributes") or {}).get("temperature"))
        await self._previsions(ts)
        defi = moteur.lire_defi(etats.get(cfg["defi"] or ""), t)
        if defi["phase"]:
            self._defi_fini_le = ts
        self._relever(ts, etats, temps, obs, ext)
        self._apprendre(ts)
        self._menage(t)
        self._presence(etats, t)
        ctx = moteur.Contexte(t, temps, ext, self.previsions, self.modeles, defi["phase"], self.memo)
        self._reglages_ailleurs(obs, defi, t)
        decisions = moteur.decider(cfg, ctx)
        self.memo["prechauffages"] = {d.piece: [d.jusqua.timestamp(), d.consigne] for d in decisions if d.genre == "prechauffage"}
        if cfg["mode"] != "observation" and not self.erreur_config:
            await self._commander(decisions, obs, t)
        await self._avertir(defi, temps, t)
        self._garder_memo()
        self._decrire(decisions, etats, temps, obs, ext, defi, t)

    async def _previsions(self, ts: float) -> None:
        if self.cfg["meteo"] and ts - self._previsions_le > 1800:
            try:
                self.previsions = await self.source.previsions(self.cfg["meteo"])
                self._previsions_le = ts
            except ErreurHA as e:
                log.warning("Prévisions : %s", e)
                self._previsions_le = ts - 1500          # nouvel essai dans 5 min

    def _relever(self, ts, etats, temps, obs, ext) -> None:
        if ts - self._releve_le < RELEVE_S:
            return
        self._releve_le = ts
        for p in self.cfg["pieces"]:
            if p["id"] not in temps:
                continue
            w = nombre((etats.get(p["puissance"] or "") or {}).get("state"))
            kw = None if w is None else w / 1000
            if kw is None:                               # pas de capteur de puissance : marche ou arrêt
                action = ((etats.get(p["climate"]) or {}).get("attributes") or {}).get("hvac_action")
                kw = {"heating": modele.KW_DEFAUT, "idle": 0.0, "off": 0.0}.get(action)
            self.base.execute("INSERT OR REPLACE INTO releves VALUES (?,?,?,?,?,?)",
                              (int(ts), p["id"], temps[p["id"]], obs.get(p["id"]), kw, ext))
        self.base.commit()

    def _apprendre(self, ts: float) -> None:
        if ts - self._modeles_le < 6 * 3600:
            return
        self._modeles_le = ts
        self.base.execute("DELETE FROM releves WHERE ts < ?", (int(ts - CONSERVATION_J * 86400),))
        self.base.execute("DELETE FROM journal WHERE ts < ?", (int(ts - 90 * 86400),))
        for p in self.cfg["pieces"]:
            lignes = self.base.execute("SELECT ts, temp, kw, ext FROM releves WHERE piece=? AND ts>? ORDER BY ts",
                                       (p["id"], int(ts - 30 * 86400))).fetchall()
            self.modeles[p["id"]] = modele.ajuster(lignes)

    def _menage(self, t: datetime) -> None:
        """Ce qui est échu s'efface."""
        ts, m = t.timestamp(), self.memo
        m["mains"] = {k: v for k, v in (m.get("mains") or {}).items() if v["jusqua"] > ts and any(p["id"] == k for p in self.cfg["pieces"])}
        s = m.get("scene")
        if s and (s["id"] not in self.cfg["scenes"] or (s.get("jusqua") and s["jusqua"] <= ts)):
            m.pop("scene")
        a = m.get("absence")
        if a and a.get("retour") and ts >= a["retour"]:
            m.pop("absence")
            if self.cfg["mode"] == "scenes" and "soir" in self.cfg["scenes"]:
                m["scene"] = {"id": "soir", "jusqua": None}
            self.noter("Heure du retour : fin de l'absence", t)

    def _presence(self, etats, t: datetime) -> None:
        """Absence automatique d'après les téléphones (facultatif). Position inconnue : on ne conclut rien."""
        gens = [(etats.get(p) or {}).get("state") for p in self.cfg["presence"]]
        if not gens:
            return
        m, ts = self.memo, t.timestamp()
        if "home" in gens:
            a = m.get("absence")
            m.pop("dehors_depuis", None)
            if a and (a.get("vu_dehors") or a.get("auto")):
                m.pop("absence")
                self.noter("De retour à la maison : fin de l'absence", t)
            return
        if any(g in (None, "unknown", "unavailable") for g in gens):
            return
        m.setdefault("dehors_depuis", ts)
        if m.get("absence"):
            m["absence"]["vu_dehors"] = True
        elif (ts - m["dehors_depuis"] >= self.cfg["reglages"]["absence_auto_h"] * 3600 and self.cfg["mode"] != "observation"
              and m.get("refus_absence") != m["dehors_depuis"] and "absence" in self.cfg["scenes"]
              and not moteur.sejour_en_cours(self.cfg, t, self.cfg["reglages"]["arrivee_avance_h"])):
            m["absence"] = {"depuis": m["dehors_depuis"], "auto": True, "retour": None}
            self.noter("Maison vide : mode absence", t)

    def _reglages_ailleurs(self, obs, defi, t: datetime) -> None:
        """Consigne changée au mur, dans Hilo, par Google ou Alexa : on la respecte."""
        ts, m = t.timestamp(), self.memo
        if self.cfg["mode"] == "observation":
            return
        cmd = m.setdefault("commandes", {})
        if defi["phase"] or ts - self._defi_fini_le < APRES_DEFI_S:
            m.pop("ecarts", None)
            return
        voulues = {k: v["consigne"] for k, v in cmd.items()}
        stables = {k: v for k, v in obs.items() if k in cmd and ts - cmd[k]["le"] > DELAI_COMMANDE_S}
        ecarts = m.setdefault("ecarts", {})
        for k, v in stables.items():
            if abs(v - voulues[k]) < 0.3:
                ecarts.pop(k, None)
            elif not ecarts.get(k) or ecarts[k]["valeur"] != v:
                ecarts[k] = {"valeur": v, "le": ts}
        murs = {k: e for k, e in ecarts.items() if k in stables and ts - e["le"] >= 45}      # vu à deux cycles de suite
        if not murs:
            return
        sid = moteur.reconnaitre_scene(self.cfg, stables, voulues)
        if sid:
            for k, v in stables.items():
                cmd[k] = {"consigne": v, "le": ts}
            self._scene(sid, t, "Hilo ou commande vocale")
            m["ecarts"] = {}
            return
        for k, e in murs.items():
            if any(ts - x["le"] < 45 for x in ecarts.values()):
                return                                 # d'autres pièces bougent encore : peut-être une scène Hilo
            fin = moteur.fin_reglage_main(self.cfg, t)
            m.setdefault("mains", {})[k] = {"consigne": e["valeur"], "jusqua": fin.timestamp(), "source": "au mur, Hilo ou voix"}
            cmd[k] = {"consigne": e["valeur"], "le": ts}
            self.noter(f"{self.piece(k)['nom']} : {e['valeur']:g} °C réglé ailleurs, respecté", t)
        m["ecarts"] = {k: e for k, e in ecarts.items() if k not in murs}

    async def _commander(self, decisions, obs, t: datetime) -> None:
        ts, cmd = t.timestamp(), self.memo.setdefault("commandes", {})
        apres_defi = ts - self._defi_fini_le < APRES_DEFI_S
        for d in decisions:
            if d.consigne is None or d.piece not in obs or abs(obs[d.piece] - d.consigne) < 0.3:
                if d.consigne is not None and d.piece in obs:
                    c = cmd.get(d.piece)
                    if not c or abs(c["consigne"] - d.consigne) >= 0.3:
                        cmd[d.piece] = {"consigne": d.consigne, "le": ts}
                continue
            c = cmd.get(d.piece)
            if c and abs(c["consigne"] - d.consigne) < 0.3 and ts - c["le"] < DELAI_COMMANDE_S:
                continue                               # déjà demandé, Hilo n'a pas encore répondu
            if c and abs(c["consigne"] - d.consigne) < 0.3 and not apres_defi and d.piece in (self.memo.get("ecarts") or {}):
                continue                               # quelqu'un vient de la changer : le prochain cycle tranchera
            if c and ts - c.get("echec", 0) < 300:
                continue                               # refus récent : on n'insiste pas chaque minute
            p = self.piece(d.piece)
            try:
                await self.source.regler(p["climate"], d.consigne)
            except ErreurHA as e:
                self.noter(f"{p['nom']} : consigne non envoyée ({e})", t)
                cmd[d.piece] = {"consigne": obs[d.piece], "le": ts, "echec": ts}     # rien n'a changé ; nouvel essai dans 5 min
                continue
            cmd[d.piece] = {"consigne": d.consigne, "le": ts}
            self.noter(f"{p['nom']} : {obs[d.piece]:g} → {d.consigne:g} °C, {d.raison}", t)

    async def _avertir(self, defi, temps, t: datetime) -> None:
        if not self.cfg["notification"]:
            return
        ts, avis = t.timestamp(), []
        annonces = self.memo.setdefault("annonces", [])
        for d in defi["prochains"]:
            deb = datetime.fromisoformat(d["debut"])
            if d["participe"] and deb > t and d["debut"] not in annonces:
                quand = "aujourd'hui" if deb.date() == t.date() else "demain" if deb.date() == t.date() + timedelta(days=1) else deb.strftime("le %d/%m")
                avis.append((d["debut"], "Défi Hilo", f"Défi {quand} de {moteur.heure_dite(deb)} à {moteur.heure_dite(datetime.fromisoformat(d['fin']))}. Rien à faire."))
        for cle, titre, texte in avis:
            annonces.append(cle)
            await self._envoyer(titre, texte)
        del annonces[:-20]
        for p in self.cfg["pieces"]:
            v = temps.get(p["id"])
            if v is not None and v < self.cfg["reglages"]["alerte_froid_c"]:
                await self._une_fois(f"froid-{p['id']}", ts, "Pièce froide", f"{p['nom']} : {v:g} °C. Vérifier la plinthe et les fenêtres.")
            if ts - self._indispo.get(p["id"], ts) > 3600:
                await self._une_fois(f"indispo-{p['id']}", ts, "Thermostat muet", f"{p['nom']} ne répond plus depuis une heure. Vérifier la passerelle Hilo.")

    async def _une_fois(self, cle, ts, titre, texte) -> None:
        if ts - self._dites.get(cle, 0) > 12 * 3600:
            self._dites[cle] = ts
            await self._envoyer(titre, texte)

    async def _envoyer(self, titre, texte) -> None:
        try:
            await self.source.notifier(titre, texte)
        except ErreurHA as e:
            log.warning("Avis non envoyé : %s", e)

    # ------------------------------------------------------------ affichage
    def piece(self, pid: str) -> dict | None:
        return next((p for p in self.cfg["pieces"] if p["id"] == pid), None)

    def _decrire(self, decisions, etats, temps, obs, ext, defi, t: datetime) -> None:
        cfg, m = self.cfg, self.memo
        scene, quand, suivante = moteur.position(cfg, t)
        active = "absence" if m.get("absence") else (m.get("scene") or {}).get("id") or (scene if cfg["mode"] != "scenes" else None)
        pieces = []
        for p, d in zip(cfg["pieces"], decisions):
            mo = self.modeles.get(p["id"]) or modele.Piece()
            w = nombre((etats.get(p["puissance"] or "") or {}).get("state"))
            action = ((etats.get(p["climate"]) or {}).get("attributes") or {}).get("hvac_action")
            pieces.append({"id": p["id"], "nom": p["nom"], "temperature": temps.get(p["id"]), "consigne": obs.get(p["id"]),
                           "voulue": d.consigne, "raison": d.raison, "genre": d.genre, "min": p["min"], "max": p["max"],
                           "chauffe": (w > 50) if w is not None else action == "heating", "disponible": p["id"] in obs, "appris": mo.appris})
        self.etat = {
            "erreur": self.erreur_config, "maj": t.isoformat(timespec="seconds"), "demo": self.source.demo, "mode": cfg["mode"], "nom": cfg["nom"],
            "configuree": bool(cfg["pieces"] and cfg["scenes"]), "pieces": pieces, "exterieur": ext,
            "plus_froid": min((v for ts, v in self.previsions if 0 <= ts - t.timestamp() <= 86400), default=None),
            "compteur_w": nombre((etats.get(cfg["compteur"] or "") or {}).get("state")), "defi": defi,
            "scenes": [{"id": k, "nom": s["nom"], "active": k == active} for k, s in cfg["scenes"].items()],
            "scene_main": bool(m.get("scene")), "absence": m.get("absence"),
            "prochain": {"quand": quand.isoformat(timespec="minutes"), "scene": cfg["scenes"][suivante]["nom"]} if quand and cfg["mode"] != "scenes" else None,
            "sejour": next(({"nom": s["nom"], "piece": s["piece"], "depart": s["depart"]} for s in [moteur.sejour_en_cours(cfg, t)] if s), None),
        }

    def journal(self, n: int = 60) -> list[dict]:
        return [{"le": datetime.fromtimestamp(ts, self.fuseau).isoformat(timespec="minutes"), "texte": x}
                for ts, x in self.base.execute("SELECT ts, texte FROM journal ORDER BY ts DESC, rowid DESC LIMIT ?", (n,))]

    # ------------------------------------------------------------ actions (boutons, voix, invitée)
    def _scene(self, sid: str, t: datetime, source: str) -> None:
        m = self.memo
        if sid not in self.cfg["scenes"]:
            raise config.ErreurConfig("Scène inconnue")
        m["mains"] = {}
        if sid == "absence":
            m.pop("scene", None)
            m["absence"] = {"depuis": t.timestamp(), "auto": False, "retour": None}
        else:
            m.pop("absence", None)
            fin = None if self.cfg["mode"] == "scenes" else moteur.fin_reglage_main(self.cfg, t).timestamp()
            m["scene"] = {"id": sid, "jusqua": fin}
        self.noter(f"Scène {self.cfg['scenes'][sid]['nom']} ({source})", t)

    async def agir(self, a: dict, source: str = "application") -> str:
        """Applique une action et rend une phrase à afficher."""
        t, m, act = self.maintenant(), self.memo, a.get("action")
        if self.cfg["mode"] == "observation" and act != "journee":
            return "Mode observation : rien n'est commandé. Passer en mode Automatique ou Scènes dans les réglages."
        async with self._verrou:
            if act == "scene":
                self._scene(a.get("scene"), t, source)
                dit = f"Scène {self.cfg['scenes'][a['scene']]['nom']} activée."
            elif act in ("piece", "ajuster"):
                p = self.piece(a.get("piece"))
                if not p:
                    raise config.ErreurConfig("Pièce inconnue")
                if act == "ajuster":
                    base = next((x for x in (nombre(x.get("voulue") or x.get("consigne")) for x in self.etat["pieces"] if x["id"] == p["id"]) if x), None)
                    if base is None:
                        raise config.ErreurConfig("Consigne inconnue pour le moment")
                    v = base + float(a["delta"])
                else:
                    v = config._temp(a.get("consigne"), p["nom"])
                v = min(p["max"], max(p["min"], round(v * 2) / 2))
                fin = moteur.fin_reglage_main(self.cfg, t)
                m.setdefault("mains", {})[p["id"]] = {"consigne": v, "jusqua": fin.timestamp(), "source": source}
                dit = f"{p['nom']} : {v:g} °C".replace(".", ",") + ("." if self.cfg["mode"] == "scenes" else f" jusqu'à {moteur.heure_dite(fin)}.")
            elif act == "liberer":
                (m.get("mains") or {}).pop(a.get("piece"), None)
                dit = "Retour au programme pour cette pièce."
            elif act == "programme":
                m["mains"] = {}
                m.pop("scene", None)
                m.pop("absence", None)
                dit = "Le programme reprend." if self.cfg["mode"] != "scenes" else "Choisir une scène."
            elif act == "depart":
                if "absence" not in self.cfg["scenes"]:
                    raise config.ErreurConfig("Il manque la scène Absence")
                retour = None
                if a.get("retour"):
                    r = moteur.moment(config._moment(a["retour"], "Retour"), self.fuseau)
                    if r <= t:
                        raise config.ErreurConfig("Le retour doit être dans le futur")
                    retour = r.timestamp()
                m["mains"] = {}
                m.pop("scene", None)
                m["absence"] = {"depuis": t.timestamp(), "auto": False, "retour": retour}
                s = moteur.sejour_en_cours(self.cfg, t, self.cfg["reglages"]["arrivee_avance_h"])
                dit = "Mode absence." + (f" La chambre de {s['nom']} reste chauffée." if s else "")
            elif act == "retour":
                m.pop("absence", None)
                m["refus_absence"] = m.get("dehors_depuis")
                if self.cfg["mode"] == "scenes" and "soir" in self.cfg["scenes"]:
                    m["scene"] = {"id": "soir", "jusqua": None}
                dit = "Bon retour : le chauffage reprend."
            else:
                raise config.ErreurConfig("Action inconnue")
            self.memo["ecarts"] = {}
            if act not in ("scene",):
                self.noter(f"{dit} ({source})", t)
            if moteur.lire_defi(self.entites.get(self.cfg["defi"] or ""), t)["phase"]:
                dit += " Un défi Hilo est en cours : ce sera appliqué à la fin."
            await self._cycle()
        return dit

    async def entendre(self, phrase: str, slots: dict) -> None:
        a = voix.comprendre(phrase, slots, self.cfg)
        if not a:
            self.noter(f"Voix : « {phrase} » pas comprise")
            return
        try:
            await self.agir(a, "voix")
        except config.ErreurConfig as e:
            self.noter(f"Voix : {e}")

    async def configurer(self, brut: dict) -> None:
        async with self._verrou:
            avant = self.cfg["mode"]
            self.cfg = await asyncio.to_thread(config.enregistrer, self.fichier, brut)
            self.erreur_config = None
            self.source.autoriser(self.cfg)
            self._previsions_le = self._modeles_le = 0.0
            if avant != self.cfg["mode"]:
                self.memo.update(mains={}, commandes={}, ecarts={})
                self.memo.pop("scene", None)
                self.noter(f"Mode {self.cfg['mode']}")
            await self._cycle()

    def decouvrir(self) -> dict:
        """Ce que Home Assistant connaît, pour l'assistant de configuration."""
        res = {"thermostats": [], "meteo": [], "defi": None, "compteur": None, "personnes": []}
        for eid, e in sorted(self.entites.items()):
            a = e.get("attributes") or {}
            nom = a.get("friendly_name") or eid
            if eid.startswith("climate."):
                bout = eid.split(".", 1)[1]
                puissance = f"sensor.{bout}_power"
                res["thermostats"].append({"climate": eid, "nom": nom, "temperature": a.get("current_temperature"), "consigne": a.get("temperature"),
                                           "puissance": puissance if puissance in self.entites else None, "genre": config.genre_probable(nom)})
            elif eid.startswith("weather."):
                res["meteo"].append(eid)
            elif eid.startswith("person."):
                res["personnes"].append({"id": eid, "nom": nom})
            elif eid.startswith("sensor.") and "next_events" in a:
                res["defi"] = eid
            elif eid.startswith("sensor.meter") and eid.endswith("_power"):
                res["compteur"] = eid
        return res

    async def boucle(self) -> None:
        try:
            self.fuseau = ZoneInfo((await self.source.reglages_ha())["time_zone"])
        except (ErreurHA, KeyError, ValueError, OSError) as e:
            log.warning("Fuseau horaire de Home Assistant illisible (%s) : %s", e, self.fuseau)
        while True:
            try:
                await self.cycle()
            except Exception:                          # un cycle raté ne doit jamais arrêter le chauffage
                log.exception("Cycle raté")
                self.etat = {**self.etat, "erreur": "Erreur interne : voir le journal de l'application"}
            await asyncio.sleep(CYCLE_S if not self.source.demo else 10)

    async def boucle_voix(self) -> None:
        while True:
            try:
                await self.source.ecouter_phrases(voix.toutes(), self.entendre)
            except Exception as e:
                log.warning("Commandes vocales : %s ; nouvel essai dans une minute", e)
            await asyncio.sleep(60)
