"""Configuration de la maison : un seul fichier, `maison.yaml`, modifiable dans l'application ou à la main.

Tout part des SCÈNES (une température par pièce) et du PROGRAMME (quelle scène, à quelle heure).
Une pièce absente d'une scène n'est pas touchée par cette scène.
"""
from __future__ import annotations

import copy
import os
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

import yaml

MODES = ("observation", "automatique", "scenes")
SCENES_BASE = {"matin": "Matin", "jour": "Journée", "soir": "Confort", "nuit": "Nuit", "absence": "Absence"}
TEMP_MIN, TEMP_MAX = 5.0, 28.0      # bornes absolues, quoi que dise le fichier

VIDE = {
    "version": 1, "nom": "Maison", "mode": "observation", "pieces": [], "scenes": {}, "programme": {"semaine": [], "fin_de_semaine": []},
    "journees": {}, "meteo": None, "defi": None, "compteur": None, "presence": [], "notification": None, "sejours": [], "plan": [],
    "reglages": {"anticipation_max_h": 3.0, "absence_auto_h": 2.0, "arrivee_avance_h": 3.0, "alerte_froid_c": 12.0},
}


class ErreurConfig(ValueError):
    pass


def simple(texte) -> str:
    """« Chambre d’amis » -> « chambre d amis »"""
    t = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]", " ", t)).strip()


def identifiant(nom: str, pris=()) -> str:
    base = simple(nom).replace(" ", "_") or "piece"
    ident, n = base, 2
    while ident in pris:
        ident, n = f"{base}_{n}", n + 1
    return ident


def _temp(v, quoi: str) -> float:
    try:
        t = round(float(v) * 2) / 2
    except (TypeError, ValueError):
        raise ErreurConfig(f"{quoi} : « {v} » n'est pas une température") from None
    if not TEMP_MIN <= t <= TEMP_MAX:
        raise ErreurConfig(f"{quoi} : {t:g} °C est hors de {TEMP_MIN:g} à {TEMP_MAX:g} °C")
    return t


def _heure(v, quoi: str) -> str:
    if isinstance(v, int):                       # YAML lit 6:30 sans guillemets comme 390 (base 60)
        v = f"{v // 60:02d}:{v % 60:02d}"
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(v).strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise ErreurConfig(f"{quoi} : « {v} » n'est pas une heure (exemple : \"06:30\")")
    return f"{int(m[1]):02d}:{m[2]}"


def _moment(v, quoi: str) -> str:
    try:
        d = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    except ValueError:
        raise ErreurConfig(f"{quoi} : date et heure illisibles (« {v} »)") from None
    return d.replace(tzinfo=None).isoformat(timespec="minutes")


def _plan(plan: list, ids: set) -> list:
    """Plan facultatif : un rectangle par pièce, unité libre. Sans thermostat : un nom seulement. Une pièce retirée quitte le plan."""
    res, vues = [], set()
    for p in plan:
        if not isinstance(p, dict):
            raise ErreurConfig("plan : une pièce est illisible")
        pid, nom = p.get("piece"), str(p.get("nom") or "").strip()[:40]
        if pid and pid not in ids:
            continue
        if not pid and not nom:
            raise ErreurConfig("plan : une pièce sans thermostat doit avoir un nom")
        if (pid or "~" + nom) in vues:
            raise ErreurConfig(f"plan : « {pid or nom} » en double")
        vues.add(pid or "~" + nom)
        try:
            x, y, l, h = (round(float(p[k]), 1) for k in ("x", "y", "l", "h"))
        except (KeyError, TypeError, ValueError):
            raise ErreurConfig("plan : il faut x, y, l et h pour chaque pièce") from None
        if not (all(-500 <= v <= 500 for v in (x, y)) and all(1 <= v <= 500 for v in (l, h))):
            raise ErreurConfig("plan : position ou taille hors limites")
        res.append({"piece": pid, **({} if pid else {"nom": nom}), "x": x, "y": y, "l": l, "h": h})
    return res


def valider(brut: dict | None) -> dict:
    """Vérifie et complète une configuration ; lève ErreurConfig avec un message lisible."""
    if brut is not None and not isinstance(brut, dict):
        raise ErreurConfig("maison.yaml : contenu illisible")
    c = copy.deepcopy(VIDE)
    for k, v in (brut or {}).items():
        if k not in VIDE:
            raise ErreurConfig(f"Réglage inconnu : « {k} »")
        if v is None:
            continue
        if not isinstance(v, type(VIDE[k])) and VIDE[k] is not None:
            raise ErreurConfig(f"« {k} » n'a pas la bonne forme")
        c[k] = {**c[k], **v} if k == "reglages" else copy.deepcopy(v)
    if c["mode"] not in MODES:
        raise ErreurConfig(f"mode : choisir {', '.join(MODES)}")
    ids, climats = set(), set()
    for p in c["pieces"]:
        for k in ("id", "nom", "climate"):
            if not p.get(k):
                raise ErreurConfig(f"Pièce sans « {k} »")
        if not re.fullmatch(r"climate\.[a-z0-9_]+", p["climate"]):
            raise ErreurConfig(f"{p['nom']} : « {p['climate']} » n'est pas un thermostat (climate.…)")
        if p["id"] in ids or p["climate"] in climats:
            raise ErreurConfig(f"{p['nom']} : pièce ou thermostat en double")
        ids.add(p["id"])
        climats.add(p["climate"])
        p["min"], p["max"] = _temp(p.get("min", 14), f"{p['nom']}, minimum"), _temp(p.get("max", 23), f"{p['nom']}, maximum")
        if p["min"] > p["max"]:
            raise ErreurConfig(f"{p['nom']} : le minimum dépasse le maximum")
        p.setdefault("puissance", None)
        p.setdefault("alias", [])
    c["plan"] = _plan(c["plan"], ids)
    for sid, s in c["scenes"].items():
        s.setdefault("nom", SCENES_BASE.get(sid, sid))
        s["temperatures"] = {pid: _temp(t, f"Scène {s['nom']}") for pid, t in (s.get("temperatures") or {}).items() if t is not None}
        inconnues = set(s["temperatures"]) - ids
        if inconnues:
            raise ErreurConfig(f"Scène {s['nom']} : pièce inconnue « {sorted(inconnues)[0]} »")
    for prof in ("semaine", "fin_de_semaine"):
        etapes = c["programme"].setdefault(prof, [])
        for e in etapes:
            e["heure"] = _heure(e.get("heure"), "Programme")
            if e.get("scene") not in c["scenes"]:
                raise ErreurConfig(f"Programme : scène inconnue « {e.get('scene')} »")
        etapes.sort(key=lambda e: e["heure"])
        if len({e["heure"] for e in etapes}) != len(etapes):
            raise ErreurConfig("Programme : deux scènes à la même heure")
    if set(c["programme"]) - {"semaine", "fin_de_semaine"}:
        raise ErreurConfig("Programme : seulement « semaine » et « fin_de_semaine »")
    jours = {}
    for j, prof in c["journees"].items():
        if prof not in ("semaine", "fin_de_semaine"):
            raise ErreurConfig(f"Journée {j} : choisir semaine ou fin_de_semaine")
        jours[j.isoformat() if isinstance(j, date) else str(j)] = prof
    c["journees"] = jours
    if c["notification"] and not re.fullmatch(r"notify\.[a-z0-9_]+", c["notification"]):
        raise ErreurConfig("notification : attendu notify.…")
    for s in c["sejours"]:
        if s.get("piece") not in ids:
            raise ErreurConfig("Séjour : choisir la chambre de l'invitée")
        s["nom"] = str(s.get("nom") or "Invitée")[:40]
        s["arrivee"], s["depart"] = _moment(s.get("arrivee"), "Arrivée"), _moment(s.get("depart"), "Départ")
        if s["depart"] <= s["arrivee"]:
            raise ErreurConfig("Séjour : le départ doit suivre l'arrivée")
        s["jour"], s["nuit"] = _temp(s.get("jour", 21), "Séjour, jour"), _temp(s.get("nuit", 19), "Séjour, nuit")
        s["lever"], s["coucher"] = _heure(s.get("lever", "07:00"), "Séjour"), _heure(s.get("coucher", "22:30"), "Séjour")
        s.setdefault("maison_occupee", True)          # elle est là le jour : programme de fin de semaine
        s.setdefault("garder_pendant_defis", False)   # sortir sa chambre des défis Hilo
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,40}", str(s.get("code") or "")):
            raise ErreurConfig("Séjour : code du lien absent ou trop court")
        s.setdefault("id", s["code"][:8])
    for k, (mn, mx) in {"anticipation_max_h": (0, 6), "absence_auto_h": (0.5, 48), "arrivee_avance_h": (0, 12),
                        "alerte_froid_c": (5, 18)}.items():
        try:
            c["reglages"][k] = min(mx, max(mn, float(c["reglages"][k])))
        except (TypeError, ValueError):
            raise ErreurConfig(f"reglages.{k} : nombre attendu") from None
    return c


def charger(fichier: Path) -> dict:
    if not fichier.is_file():
        return valider(None)
    try:
        return valider(yaml.safe_load(fichier.read_text(encoding="utf-8")))
    except yaml.YAMLError as e:
        raise ErreurConfig(f"maison.yaml : erreur d'écriture YAML ({getattr(e, 'problem_mark', '')})") from None


def enregistrer(fichier: Path, cfg: dict) -> dict:
    cfg = valider(cfg)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    if fichier.is_file():
        fichier.with_suffix(".precedent.yaml").write_bytes(fichier.read_bytes())
    tmp = fichier.with_suffix(".tmp")
    tmp.write_text("# Configuration de Chauffage Hilo (voir docs/configuration.md)\n"
                   + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    os.replace(tmp, fichier)
    return cfg


# ------------------------------------------------------------------ première proposition

TEMPERATURES = {   # genre de pièce -> matin, journée (maison vide), soir, nuit, absence
    "jour": (20, 17, 20.5, 17, 15), "chambre": (18, 16.5, 18, 17, 15), "autre": (17, 16, 17, 16, 14),
}


def genre_probable(nom: str) -> str | None:
    n = simple(nom)
    if re.search(r"plancher|bain|chauffe eau|garage", n):
        return None                                 # pas proposé : à choisir soi-même
    if re.search(r"chambre|dortoir|bureau", n):
        return "chambre"
    if re.search(r"salon|sejour|cuisine|manger|vivoir|boudoir", n):
        return "jour"
    return "autre"


def proposer(pieces: list[dict], habitudes: dict) -> dict:
    """Scènes et programme de départ, d'après le genre des pièces et les heures de la maison."""
    present = bool(habitudes.get("maison_le_jour"))
    scenes = {}
    for i, (sid, nom) in enumerate(SCENES_BASE.items()):
        temps = {}
        for p in pieces:
            t = TEMPERATURES.get(p.get("genre") or "autre", TEMPERATURES["autre"])
            temps[p["id"]] = t[2] if (sid == "jour" and present and p.get("genre") == "jour") else t[i]
        scenes[sid] = {"nom": nom, "temperatures": temps}
    h = {**{"lever": "06:30", "depart": "08:00", "retour": "17:00", "coucher": "22:30",
            "lever_fds": "08:00", "coucher_fds": "23:00"}, **{k: v for k, v in habitudes.items() if v}}
    semaine = [{"heure": h["lever"], "scene": "matin"}, {"heure": h["depart"], "scene": "jour"},
               {"heure": h["retour"], "scene": "soir"}, {"heure": h["coucher"], "scene": "nuit"}]
    return {"scenes": scenes, "programme": {
        "semaine": semaine, "fin_de_semaine": [{"heure": h["lever_fds"], "scene": "soir"}, {"heure": h["coucher_fds"], "scene": "nuit"}]}}
