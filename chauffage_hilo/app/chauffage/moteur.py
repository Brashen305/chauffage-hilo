"""Décisions : quelle consigne pour chaque pièce, maintenant, et pourquoi. Fonctions pures, sans réseau.

Priorité, de la plus forte à la plus faible :
  1. défi Hilo en cours : on ne touche à rien (changer une consigne pendant un défi retire le thermostat du défi) ;
  2. réglage à la main (application, mur, application Hilo, Google, Alexa), jusqu'au prochain changement ;
  3. séjour d'une invitée, pour sa chambre ;
  4. absence ;
  5. scène choisie à la main, jusqu'au prochain changement ;
  6. programme, avec préchauffage selon la météo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .modele import Piece, duree_montee_h

PHASES_DEFI = {"pre_cold": "préparation", "appreciation": "préparation", "pre_heat": "préchauffage", "reduction": "réduction",
               "on": "réduction", "recovery": "reprise"}


@dataclass
class Decision:
    piece: str
    consigne: float | None            # None : ne pas toucher
    raison: str
    genre: str                        # defi | main | invitee | absence | scene | prechauffage | programme | aucun
    jusqua: datetime | None = None


@dataclass
class Contexte:
    maintenant: datetime                                   # avec fuseau
    temperatures: dict[str, float] = field(default_factory=dict)
    exterieur: float | None = None
    previsions: list[tuple[float, float]] = field(default_factory=list)   # (ts, °C)
    modeles: dict[str, Piece] = field(default_factory=dict)
    phase_defi: str | None = None
    memo: dict = field(default_factory=dict)               # mains, scene, absence


def moment(texte: str, tz) -> datetime:
    return datetime.fromisoformat(texte).replace(tzinfo=tz)


def sejour_en_cours(cfg: dict, t: datetime, avance_h: float = 0.0) -> dict | None:
    for s in cfg["sejours"]:
        if moment(s["arrivee"], t.tzinfo) - timedelta(hours=avance_h) <= t < moment(s["depart"], t.tzinfo):
            return s
    return None


def profil(cfg: dict, jour, tz) -> str:
    """« semaine » ou « fin_de_semaine » ; une invitée à la maison le jour compte comme une fin de semaine."""
    special = cfg["journees"].get(jour.isoformat())
    if special:
        return special
    if jour.weekday() >= 5:
        return "fin_de_semaine"
    midi = datetime(jour.year, jour.month, jour.day, 12, tzinfo=tz)
    s = sejour_en_cours(cfg, midi)
    return "fin_de_semaine" if s and s["maison_occupee"] else "semaine"


def etapes(cfg: dict, t: datetime, jours: range) -> list[tuple[datetime, str]]:
    res = []
    for d in jours:
        jour = t.date() + timedelta(days=d)
        for e in cfg["programme"][profil(cfg, jour, t.tzinfo)]:
            h, m = map(int, e["heure"].split(":"))
            res.append((datetime(jour.year, jour.month, jour.day, h, m, tzinfo=t.tzinfo), e["scene"]))
    return res


def position(cfg: dict, t: datetime) -> tuple[str | None, datetime | None, str | None]:
    """(scène du programme maintenant, moment du prochain changement, scène suivante)"""
    actuelle, prochain = None, (None, None)
    for quand, scene in etapes(cfg, t, range(-7, 8)):
        if quand <= t:
            actuelle = scene
        elif prochain[0] is None:
            prochain = (quand, scene)
    return actuelle, prochain[0], prochain[1]


def temperature_scene(cfg: dict, scene: str | None, piece: dict) -> float | None:
    v = ((cfg["scenes"].get(scene) or {}).get("temperatures") or {}).get(piece["id"])
    return None if v is None else min(piece["max"], max(piece["min"], v))


def exterieur_prevu(ctx: Contexte, a: datetime) -> float:
    """Le plus froid entre maintenant et `a` (prévisions horaires), sinon la mesure, sinon −10 °C."""
    t0, t1 = ctx.maintenant.timestamp() - 3600, a.timestamp() + 3600
    vals = [v for ts, v in ctx.previsions if t0 <= ts <= t1]
    if ctx.exterieur is not None:
        vals.append(ctx.exterieur)
    return min(vals) if vals else -10.0


def _avance(cfg: dict, ctx: Contexte, piece: dict, quand: datetime, cible: float) -> tuple[float, bool, float]:
    ext = exterieur_prevu(ctx, quand)
    temp = ctx.temperatures.get(piece["id"])
    if temp is None:
        return 0.0, True, ext
    h, ok = duree_montee_h(ctx.modeles.get(piece["id"]) or Piece(), temp, cible, ext, cfg["reglages"]["anticipation_max_h"])
    return h, ok, ext


def deja_parti(ctx: Contexte, piece: dict, quand: datetime, cible: float) -> bool:
    return (ctx.memo.get("prechauffages") or {}).get(piece["id"]) == [quand.timestamp(), cible]


def _dite(h: float) -> str:
    m = round(h * 60 / 5) * 5
    return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def heure_dite(d: datetime) -> str:
    return f"{d.hour}\u00a0h" + (f"\u00a0{d.minute:02d}" if d.minute else "")


def _programme(cfg: dict, ctx: Contexte, piece: dict) -> Decision:
    t = ctx.maintenant
    scene, _, _ = position(cfg, t)
    actuelle = temperature_scene(cfg, scene, piece)
    suivantes = [(q, s) for q, s in etapes(cfg, t, range(0, 2)) if q > t]
    for quand, suivante in suivantes:
        if quand - t > timedelta(hours=cfg["reglages"]["anticipation_max_h"]):
            break
        cible = temperature_scene(cfg, suivante, piece)
        if cible is None or (actuelle is not None and cible <= actuelle):
            continue
        h, _, ext = _avance(cfg, ctx, piece, quand, cible)
        if deja_parti(ctx, piece, quand, cible):               # commencé : on continue, même si la pièce a gagné un demi-degré
            return Decision(piece["id"], cible, f"préchauffage pour {heure_dite(quand)}", "prechauffage", quand)
        if h > 0 and quand - t <= timedelta(hours=h):
            return Decision(piece["id"], cible, f"préchauffage pour {heure_dite(quand)} ({_dite(h)} d'avance, {ext:.0f} °C dehors)",
                            "prechauffage", quand)
    if actuelle is None:
        return Decision(piece["id"], None, "pas dans cette scène", "aucun")
    return Decision(piece["id"], actuelle, f"programme : {cfg['scenes'][scene]['nom']}", "programme",
                    suivantes[0][0] if suivantes else None)


def _invitee(cfg: dict, ctx: Contexte, piece: dict) -> Decision | None:
    t, avance = ctx.maintenant, cfg["reglages"]["arrivee_avance_h"]
    s = next((s for s in cfg["sejours"] if s["piece"] == piece["id"]
              and moment(s["arrivee"], t.tzinfo) - timedelta(hours=avance) <= t < moment(s["depart"], t.tzinfo)), None)
    if s is None:
        return None
    hm = t.strftime("%H:%M")
    lever, coucher = s["lever"], s["coucher"]
    jour = lever <= hm < coucher if lever < coucher else not coucher <= hm < lever
    v = min(piece["max"], max(piece["min"], s["jour"] if jour else s["nuit"]))
    avant = t < moment(s["arrivee"], t.tzinfo)
    return Decision(piece["id"], v, f"chambre de {s['nom']}" + (" (on prépare son arrivée)" if avant else ", jour" if jour else ", nuit"),
                    "invitee")


def decider(cfg: dict, ctx: Contexte) -> list[Decision]:
    t, memo = ctx.maintenant, ctx.memo
    scene_main = memo.get("scene")
    absence = memo.get("absence")
    res = []
    for p in cfg["pieces"]:
        inv = _invitee(cfg, ctx, p)
        if ctx.phase_defi:
            s = sejour_en_cours(cfg, t)
            if not (s and s["garder_pendant_defis"] and s["piece"] == p["id"] and ctx.phase_defi in ("reduction", "on")):
                res.append(Decision(p["id"], None, f"défi Hilo ({PHASES_DEFI[ctx.phase_defi]}) : Hilo s'en occupe", "defi"))
                continue
        main = (memo.get("mains") or {}).get(p["id"])
        if main and main["jusqua"] > t.timestamp():
            fin = datetime.fromtimestamp(main["jusqua"], t.tzinfo)
            fin_dite = "" if cfg["mode"] == "scenes" else f", jusqu'à {heure_dite(fin)}"
            res.append(Decision(p["id"], main["consigne"], f"réglé à la main ({main['source']}){fin_dite}", "main", fin))
        elif inv:
            res.append(inv)
        elif absence:
            v = temperature_scene(cfg, "absence", p)
            retour = absence.get("retour")
            if retour and v is not None:                       # retour annoncé : la maison est chaude à l'arrivée
                q = datetime.fromtimestamp(retour, t.tzinfo)
                scene = position(cfg, q)[0] if cfg["mode"] != "scenes" else "soir"
                cible = temperature_scene(cfg, scene, p)
                if cible is not None and cible > v:
                    h, _, _ = _avance(cfg, ctx, p, q, cible)
                    if q - t <= timedelta(hours=h) or deja_parti(ctx, p, q, cible):
                        res.append(Decision(p["id"], cible, f"préchauffage pour le retour de {heure_dite(q)}", "prechauffage", q))
                        continue
            res.append(Decision(p["id"], v, "absence" if v is not None else "pas dans la scène Absence", "absence" if v is not None else "aucun"))
        elif scene_main:
            v = temperature_scene(cfg, scene_main["id"], p)
            nom = (cfg["scenes"].get(scene_main["id"]) or {}).get("nom", "?")
            res.append(Decision(p["id"], v, f"scène {nom}" if v is not None else f"pas dans la scène {nom}", "scene" if v is not None else "aucun"))
        elif cfg["mode"] == "scenes":
            res.append(Decision(p["id"], None, "aucune scène choisie", "aucun"))
        else:
            res.append(_programme(cfg, ctx, p))
    return res


# ------------------------------------------------------------------ défis Hilo

def lire_defi(etat: dict | None, t: datetime) -> dict:
    """Phase en cours et prochains défis, d'après le capteur de l'intégration Hilo.

    Piège connu : hors défi le capteur vaut « off » (ou scheduled, completed), ce n'est PAS une phase.
    S'il devient indisponible en plein défi, les heures annoncées servent de relais."""
    evs = []
    for e in ((etat or {}).get("attributes") or {}).get("next_events") or []:
        ph = {}
        for k, v in (e.get("phases") or {}).items():
            try:
                d = datetime.fromisoformat(str(v))
                ph[k] = d if d.tzinfo else d.replace(tzinfo=t.tzinfo)
            except ValueError:
                continue
        if "reduction_start" in ph and "reduction_end" in ph:
            evs.append((ph, e))
    evs.sort(key=lambda x: x[0]["reduction_start"])
    participe = lambda e: e.get("participating") is not False
    brut = (etat or {}).get("state")
    phase = brut if brut in PHASES_DEFI else None
    en_cours = next(((p, e) for p, e in evs if min(p.values()) <= t < max(p.values())), None)
    if en_cours and not participe(en_cours[1]):
        phase = None
    elif phase is None and en_cours and brut in (None, "unknown", "unavailable"):
        p = en_cours[0]
        phase = "reduction" if p["reduction_start"] <= t < p["reduction_end"] else "recovery" if t >= p["reduction_end"] else "pre_heat"
    prochains = [{"debut": p["reduction_start"].astimezone(t.tzinfo).isoformat(timespec="minutes"),
                  "fin": p["reduction_end"].astimezone(t.tzinfo).isoformat(timespec="minutes"),
                  "participe": participe(e), "recompense": e.get("reward")} for p, e in evs if p["reduction_end"] > t]
    return {"phase": phase, "phase_dite": PHASES_DEFI.get(phase), "prochains": prochains}


# ------------------------------------------------------------------ réglages faits ailleurs

def reconnaitre_scene(cfg: dict, observees: dict[str, float], voulues: dict[str, float]) -> str | None:
    """Une scène lancée dans Hilo (ou « Alexa, active Nuit ») change toutes les pièces d'un coup : si les consignes
    correspondent exactement à une de nos scènes, on la reconnaît, au lieu d'y voir autant de réglages à la main."""
    changees = {p for p in observees if p in voulues and abs(observees[p] - voulues[p]) >= 0.3}
    if len(changees) < 2:
        return None
    for sid in cfg["scenes"]:
        temps = {p["id"]: temperature_scene(cfg, sid, p) for p in cfg["pieces"]}
        temps = {k: v for k, v in temps.items() if v is not None and k in observees}
        if changees <= set(temps) and all(abs(observees[k] - v) < 0.3 for k, v in temps.items()):
            return sid
    return None


def fin_reglage_main(cfg: dict, t: datetime) -> datetime:
    """Un réglage à la main tient jusqu'au prochain changement du programme (1 h au moins, 12 h au plus)."""
    if cfg["mode"] == "scenes":
        return t + timedelta(days=365)              # jusqu'à la prochaine scène choisie
    _, prochain, _ = position(cfg, t)
    fin = prochain or t + timedelta(hours=12)
    if fin - t < timedelta(hours=1):
        fin = next((q for q, _ in etapes(cfg, t, range(0, 3)) if q - t >= timedelta(hours=1)), t + timedelta(hours=1))
    return min(fin, t + timedelta(hours=12))
