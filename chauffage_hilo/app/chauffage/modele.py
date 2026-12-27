"""Ce que l'application apprend de chaque pièce, pour chauffer juste assez tôt.

    dT/dt = chauffe · P(kW)  −  pertes · (T_pièce − T_extérieur)  +  apports

Ajusté par moindres carrés sur les relevés (fenêtres de 30 min, car les thermostats Hilo arrondissent au 0,5 °C),
ramené vers des valeurs prudentes tant que les données manquent. Python pur, aucune dépendance.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

A_PRIORI = (1.2, 0.05, 0.05)               # °C/h par kW ; par h ; °C/h
BORNES = ((0.2, 6.0), (0.005, 0.3), (-0.3, 0.8))
KW_DEFAUT = 1.5
FENETRE_S = 1800
FENETRES_CHAUFFE_MIN = 24                  # 12 h de chauffage observé avant de faire confiance aux relevés


@dataclass
class Piece:
    chauffe: float = A_PRIORI[0]
    pertes: float = A_PRIORI[1]
    apports: float = A_PRIORI[2]
    kw_max: float = KW_DEFAUT
    fenetres: int = 0
    appris: bool = False

    def dict(self) -> dict:
        return asdict(self)


def _resoudre(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [ligne[:] + [b[i]] for i, ligne in enumerate(a)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[pivot] = m[pivot], m[i]
        for r in range(n):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [x - f * y for x, y in zip(m[r], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def ajuster(releves: list[tuple[float, float, float | None, float | None]]) -> Piece:
    """releves : (ts, température, kW, extérieur), aux 5 minutes environ."""
    pts = [r for r in releves if r[2] is not None and r[3] is not None]
    kws = sorted(r[2] for r in pts if r[2] > 0.2)
    kw_max = kws[int(0.95 * (len(kws) - 1))] if len(kws) >= 12 else KW_DEFAUT
    fen, i = [], 0
    while i < len(pts):
        j = i
        while j + 1 < len(pts) and pts[j + 1][0] - pts[i][0] <= FENETRE_S and pts[j + 1][0] - pts[j][0] < 900:
            j += 1
        dt = (pts[j][0] - pts[i][0]) / 3600
        if dt >= 0.4:
            seg = pts[i:j]
            kw = sum(r[2] for r in seg) / len(seg)
            ecart = sum(r[3] - r[1] for r in seg) / len(seg)
            fen.append(((pts[j][1] - pts[i][1]) / dt, kw, ecart))
        i = max(j, i + 1)
    chauffees = sum(1 for f in fen if f[1] > 0.1 * kw_max)
    res = Piece(kw_max=round(max(0.3, kw_max), 2), fenetres=len(fen))
    if chauffees < FENETRES_CHAUFFE_MIN:
        return res
    # régression ramenée vers les valeurs de départ (poids : une journée de relevés environ)
    poids = (30.0, 30.0 * 400, 60.0)
    a = [[0.0] * 3 for _ in range(3)]
    b = [0.0] * 3
    for y, kw, ecart in fen:
        x = (kw, ecart, 1.0)
        for r in range(3):
            b[r] += x[r] * y
            for c in range(3):
                a[r][c] += x[r] * x[c]
    for r in range(3):
        a[r][r] += poids[r]
        b[r] += poids[r] * A_PRIORI[r]
    coefs = [min(mx, max(mn, v)) for v, (mn, mx) in zip(_resoudre(a, b), BORNES)]
    res.chauffe, res.pertes, res.apports = (round(v, 4) for v in coefs)
    res.appris = True
    return res


def duree_montee_h(p: Piece, depart: float, cible: float, exterieur: float, max_h: float) -> tuple[float, bool]:
    """Heures de chauffage à pleine puissance pour passer de `depart` à `cible` (−0,2 °C). (durée, atteint ?)"""
    t, h, pas = depart, 0.0, 1 / 12
    while t < cible - 0.2:
        if h >= max_h:
            return max_h, False
        t += pas * (p.chauffe * p.kw_max - p.pertes * (t - exterieur) + p.apports)
        h += pas
    return h, True
