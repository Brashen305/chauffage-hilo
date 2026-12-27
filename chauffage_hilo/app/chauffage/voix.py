"""Commandes vocales : phrases déclarées à Home Assistant (Assist), et ce qu'elles font.

« Règle le salon à 20 degrés » n'est pas ici : Assist, Google et Alexa savent déjà le faire seuls. L'application voit
le changement et le respecte jusqu'au prochain changement du programme.
Dans ces phrases, ( | ) est un choix, [ ] est facultatif, { } est un mot variable. Pas d'apostrophe ni de ponctuation.
"""
from __future__ import annotations

from .config import simple

PHRASES = {
    "depart": ["(je pars|on part|je sors|je quitte la maison)", "[active|mets] [le] mode absence"],
    "retour": ["(je reviens|on revient|je rentre|on rentre)", "(je suis|on est) (là|rentrée|rentré|rentrés|rentrées|revenue|revenu|revenus|revenues|de retour|à la maison)"],
    "nuit": ["bonne nuit", "(je vais|on va) (me|nous|se) coucher"],
    "programme": ["(reprends|remets|suis) (le programme|le programme de chauffage)", "chauffage (normal|automatique)"],
    "froid": ["(il fait|on a) [trop] froid [dans|à] [le|la] {piece}", "[monte|augmente] un peu [le chauffage] [dans|de|du] [le|la] {piece}"],
    "chaud": ["(il fait|on a) [trop] chaud [dans|à] [le|la] {piece}", "[baisse|diminue] un peu [le chauffage] [dans|de|du] [le|la] {piece}"],
    "scene": ["(active|lance|démarre) [le|la] (mode|scène|ambiance) {scene}"],
}
# Un verbe facultatif laisserait passer « un peu salon » : sans danger, mais on garde le verbe obligatoire.
PHRASES["froid"][1] = PHRASES["froid"][1].replace("[monte|augmente]", "(monte|augmente)")
PHRASES["chaud"][1] = PHRASES["chaud"][1].replace("[baisse|diminue]", "(baisse|diminue)")


def toutes() -> list[str]:
    return [p for liste in PHRASES.values() for p in liste]


def _trouver(texte: str, choix: list[tuple[str, list[str]]]) -> str | None:
    """Identifiant dont un des noms correspond au texte (exact d'abord, puis contenu)."""
    t = simple(texte)
    for mot in ("dans ", "a ", "la ", "le ", "l ", "du ", "de ", "ma ", "mon "):
        t = t.removeprefix(mot)
    for ident, noms in choix:
        if t in [simple(n) for n in noms]:
            return ident
    for ident, noms in choix:
        if any(simple(n) and f" {simple(n)} " in f" {t} " for n in noms):
            return ident
    return None


def comprendre(phrase: str, slots: dict, cfg: dict) -> dict | None:
    """Phrase entendue -> action de l'application (même format que les boutons), ou None."""
    t = simple(phrase)
    pieces = [(p["id"], [p["nom"], *p["alias"]]) for p in cfg["pieces"]]
    scenes = [(sid, [s["nom"], sid]) for sid, s in cfg["scenes"].items()]
    if slots.get("scene"):
        sid = _trouver(slots["scene"], scenes)
        return {"action": "scene", "scene": sid} if sid else None
    if slots.get("piece"):
        pid = _trouver(slots["piece"], pieces)
        sens = -1 if ("chaud " in t + " " or t.startswith(("baisse", "diminue"))) else 1
        return {"action": "ajuster", "piece": pid, "delta": float(sens)} if pid else None
    if "bonne nuit" in t or "coucher" in t:
        return {"action": "scene", "scene": "nuit"} if "nuit" in cfg["scenes"] else None
    if "programme" in t or t.startswith("chauffage "):
        return {"action": "programme"}
    if "absence" in t or t in ("je pars", "on part", "je sors", "je quitte la maison"):
        return {"action": "depart"}
    if t.startswith(("je reviens", "on revient", "je rentre", "on rentre", "je suis", "on est")):
        return {"action": "retour"}
    return None
