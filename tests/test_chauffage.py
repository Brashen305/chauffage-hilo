import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml
from aiohttp.test_utils import TestClient, TestServer

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "chauffage_hilo" / "app"))
from chauffage import config, modele, moteur, voix  # noqa: E402
from chauffage.appli import Application  # noqa: E402
from chauffage.demo import MaisonDemo  # noqa: E402
from chauffage.ha import ClientHA, ErreurHA  # noqa: E402
from chauffage.serveur import Serveur  # noqa: E402

TZ = ZoneInfo("America/Toronto")
LUNDI = datetime(2027, 1, 11, 0, 0, tzinfo=TZ)


def maison(mode="automatique", **plus):
    pieces = [{"id": k, "nom": n, "climate": f"climate.{k}", "puissance": f"sensor.{k}_power", "genre": g} for k, n, g in
              [("salon", "Salon", "jour"), ("cuisine", "Cuisine", "jour"), ("chambre", "Chambre", "chambre"), ("chambre_d_amis", "Chambre d'amis", "autre")]]
    prop = config.proposer(pieces, {})
    for p in pieces:
        p.pop("genre")
    return config.valider({"mode": mode, "pieces": pieces, **prop, "meteo": "weather.maison", "defi": "sensor.defi_hilo", **plus})


def sejour(**k):
    return {"nom": "Léa", "piece": "chambre_d_amis", "arrivee": "2027-01-11T17:00", "depart": "2027-01-29T10:00", "code": "abcdefgh1234", **k}


@pytest.fixture
def banc(tmp_path):
    def faire(cfg, debut=LUNDI, **k):
        src = MaisonDemo(debut, vitesse=0, defis=k.pop("defis", False), **k)
        config.enregistrer(tmp_path / "maison.yaml", cfg)
        return Application(src, tmp_path), src
    return faire


async def passer(app, src, minutes):
    for _ in range(minutes):
        src.avancer(60)
        await app.cycle()


def lancer(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- configuration
def test_config_exemple_valide_et_messages_clairs():
    config.valider(yaml.safe_load((RACINE / "exemples" / "maison.exemple.yaml").read_text(encoding="utf-8")))
    c = maison()
    c["scenes"]["soir"]["temperatures"]["salon"] = 200
    with pytest.raises(config.ErreurConfig, match="hors de"):
        config.valider(c)
    with pytest.raises(config.ErreurConfig, match="inconnu"):
        config.valider({"chauffe_eau": 1})


def test_heure_yaml_sans_guillemets():
    assert config._heure(yaml.safe_load("6:30"), "x") == "06:30"


def test_plancher_et_chauffe_eau_jamais_proposes():
    assert config.genre_probable("Salle de bain") is None
    assert config.genre_probable("Chauffe-eau") is None
    assert config.genre_probable("Chambre d'amis") == "chambre"


def test_fichier_abime_ne_pilote_rien(tmp_path):
    (tmp_path / "maison.yaml").write_text("mode: nimporte", encoding="utf-8")
    src = MaisonDemo(LUNDI, vitesse=0)
    app = Application(src, tmp_path)
    lancer(app.cycle())
    assert "mode" in app.etat["erreur"] and not src.commandes


# ---------------------------------------------------------------- programme et météo
def test_observation_ne_commande_jamais(banc):
    app, src = banc(maison("observation"))
    lancer(passer(app, src, 60 * 24))
    assert src.commandes == []
    assert "observation" in lancer(app.agir({"action": "scene", "scene": "soir"}))


def test_journee_automatique(banc):
    app, src = banc(maison(), exterieur=-5)
    async def scenario():
        await passer(app, src, 60 * 3)
        assert src.consigne["salon"] == 17
        await passer(app, src, 60 * 4 + 30)       # 7 h 30 : matin
        assert src.consigne["salon"] == 20
        await passer(app, src, 60 * 3)
        assert src.consigne["salon"] == 17
        await passer(app, src, 60 * 9)            # 19 h 30
        assert src.consigne["salon"] == 20.5 and src.temp["salon"] > 19.8
    lancer(scenario())
    assert len(src.commandes) < 30                # aucun bavardage vers Hilo


def test_plus_froid_part_plus_tot(tmp_path):
    departs = {}
    for ext in (0, -28):
        d = tmp_path / str(ext)
        config.enregistrer(d / "maison.yaml", maison())
        src = MaisonDemo(LUNDI.replace(hour=9), exterieur=ext, vitesse=0, defis=False)
        app = Application(src, d)
        lancer(passer(app, src, 60 * 9))
        departs[ext] = next(t for t, e, c in src.commandes if e == "climate.chambre" and c == 18 and t.hour > 10)
    assert departs[-28] < departs[0] < LUNDI.replace(hour=17)
    assert departs[-28] >= LUNDI.replace(hour=14)


def test_jour_special_et_piece_hors_scene(banc):
    c = maison(journees={"2027-01-11": "fin_de_semaine"})
    assert moteur.profil(c, LUNDI.date(), TZ) == "fin_de_semaine"
    del c["scenes"]["soir"]["temperatures"]["cuisine"]
    d = moteur.decider(c, moteur.Contexte(LUNDI.replace(hour=12)))
    assert next(x for x in d if x.piece == "cuisine").consigne is None


# ---------------------------------------------------------------- défis
def test_aucune_commande_pendant_un_defi(banc):
    app, src = banc(maison(), LUNDI.replace(hour=11), defis=True)
    async def scenario():
        await passer(app, src, 60 * 10 + 30)
        assert src.consigne["salon"] == 20.5      # après la reprise, le programme revient
    lancer(scenario())
    pendant = [c for c in src.commandes if LUNDI.replace(hour=13, minute=1) < c[0] < LUNDI.replace(hour=20, minute=50)]
    assert pendant == []
    assert not app.memo.get("mains")              # les consignes de Hilo ne sont pas prises pour des réglages à la main


def test_off_n_est_pas_une_phase():
    for brut in ("off", "scheduled", "completed", "unknown", None):
        assert moteur.lire_defi({"state": brut, "attributes": {}}, LUNDI)["phase"] is None


def test_capteur_muet_pendant_le_defi():
    src = MaisonDemo(LUNDI.replace(hour=10), vitesse=0)
    e = lancer(src.etats())["sensor.defi_hilo"]
    e = {**e, "state": "unavailable"}
    assert moteur.lire_defi(e, LUNDI.replace(hour=17))["phase"] == "reduction"
    assert moteur.lire_defi(e, LUNDI.replace(hour=12))["phase"] is None
    e["attributes"]["next_events"][0]["participating"] = False
    assert moteur.lire_defi({**e, "state": "reduction"}, LUNDI.replace(hour=17))["phase"] is None


def test_defi_annonce_une_seule_fois(banc):
    app, src = banc(maison(notification="notify.mobile_app_telephone"), LUNDI.replace(hour=8), defis=True)
    lancer(passer(app, src, 30))
    assert [a[1].replace("\u00a0", " ") for a in src.avis if a[0] == "Défi Hilo"] == ["Défi aujourd'hui de 16 h à 20 h. Rien à faire."]


# ---------------------------------------------------------------- réglages à la main, scènes Hilo
def test_reglage_au_mur_respecte_puis_programme(banc):
    app, src = banc(maison(), LUNDI.replace(hour=18))
    async def scenario():
        await passer(app, src, 10)
        src.consigne["salon"] = 22.0
        await passer(app, src, 60)
        assert src.consigne["salon"] == 22.0 and app.memo["mains"]["salon"]["consigne"] == 22.0
        await passer(app, src, 60 * 4)            # 22 h 30 passé : nuit
        assert src.consigne["salon"] == 17
    lancer(scenario())


def test_scene_hilo_a_la_voix_reconnue(banc):
    app, src = banc(maison(), LUNDI.replace(hour=18))
    async def scenario():
        await passer(app, src, 10)
        for k, v in app.cfg["scenes"]["absence"]["temperatures"].items():
            src.consigne[k] = v
            await passer(app, src, 1)             # Hilo change les pièces une à une
        await passer(app, src, 60 * 8)
        assert app.memo.get("absence") and not app.memo["mains"]
        assert src.consigne["salon"] == 15        # et l'absence tient, malgré le changement de 22 h 30
        await app.agir({"action": "retour"})
        assert src.consigne["salon"] == 17
    lancer(scenario())


def test_mode_scenes_rien_d_automatique(banc):
    app, src = banc(maison("scenes"))
    async def scenario():
        await passer(app, src, 60 * 10)
        assert src.commandes == []
        await app.agir({"action": "scene", "scene": "soir"})
        assert src.consigne["salon"] == 20.5
        await passer(app, src, 60 * 30)
        assert src.consigne["salon"] == 20.5
    lancer(scenario())


def test_refus_de_ha_ne_boucle_pas(banc):
    app, src = banc(maison(), LUNDI.replace(hour=18))
    essais = []
    async def refuse(e, c):
        essais.append(e)
        raise ErreurHA("verrou")
    src.regler = refuse
    lancer(passer(app, src, 20))
    assert len(essais) <= 4 * 5


# ---------------------------------------------------------------- invitée et absence
def test_invitee_plusieurs_semaines(banc):
    app, src = banc(maison(sejours=[sejour()]), LUNDI.replace(hour=9))
    async def scenario():
        await passer(app, src, 60 * 4)
        assert src.consigne["chambre_d_amis"] < 20     # pas encore
        await passer(app, src, 90)                     # 14 h 30 : on prépare la chambre
        assert src.consigne["chambre_d_amis"] == 21
        await passer(app, src, 60 * 9)                 # 23 h 30
        assert src.consigne["chambre_d_amis"] == 19
        await passer(app, src, 60 * 11 + 30)           # mardi 11 h : elle est là, le séjour reste chaud
        assert src.consigne["salon"] == 20.5
        await app.agir({"action": "depart"})
        assert src.consigne["salon"] == 15 and src.consigne["chambre_d_amis"] == 21
    lancer(scenario())


def test_invitee_gardee_au_chaud_pendant_un_defi():
    c = maison(sejours=[sejour(garder_pendant_defis=True)])
    t = LUNDI.replace(hour=18)
    d = {x.piece: x for x in moteur.decider(c, moteur.Contexte(t, phase_defi="reduction"))}
    assert d["chambre_d_amis"].consigne == 21 and d["salon"].consigne is None
    d = {x.piece: x for x in moteur.decider(maison(sejours=[sejour()]), moteur.Contexte(t, phase_defi="reduction"))}
    assert d["chambre_d_amis"].consigne is None


def test_presence_et_invitee_annoncee_la_veille(banc):
    app, src = banc(maison(presence=["person.demo"], sejours=[sejour(arrivee="2027-01-12T17:00")]), LUNDI.replace(hour=18))
    async def scenario():
        await passer(app, src, 5)
        src.personnes["person.demo"] = "not_home"
        await passer(app, src, 60)
        assert not app.memo.get("absence")
        await passer(app, src, 70)
        assert app.memo.get("absence")                 # le séjour du lendemain ne bloque pas l'absence
        src.personnes["person.demo"] = "home"
        await passer(app, src, 2)
        assert not app.memo.get("absence")
    lancer(scenario())


def test_retour_annonce_prechauffe(banc):
    app, src = banc(maison(), LUNDI.replace(hour=8))
    async def scenario():
        await app.cycle()
        await app.agir({"action": "depart", "retour": "2027-01-13T18:00"})
        await passer(app, src, 60 * 24)
        assert src.consigne["salon"] == 15
        await passer(app, src, 60 * 34 - 5)
        assert src.temp["salon"] > 19.5 or src.consigne["salon"] == 20.5
        await passer(app, src, 10)
        assert not app.memo.get("absence")
    lancer(scenario())


# ---------------------------------------------------------------- apprentissage
def test_apprentissage_retrouve_la_piece():
    src = MaisonDemo(LUNDI, exterieur=-12, vitesse=0, defis=False)
    rel = []
    for i in range(12 * 24 * 10):
        src.consigne["chambre"] = 20 if (i // 36) % 2 else 16
        src.avancer(300)
        rel.append((src.t.timestamp(), round(src.temp["chambre"] * 2) / 2, src.kw["chambre"], src.exterieur(src.t)))
    p = modele.ajuster(rel)
    assert p.appris and abs(p.kw_max - 1.5) < 0.05
    vrai, _ = modele.duree_montee_h(modele.Piece(1.5, 0.05, 0.05, 1.5), 16, 19, -12, 24)
    appris, _ = modele.duree_montee_h(p, 16, 19, -12, 24)
    assert vrai < 24 and abs(appris - vrai) < 0.35 * vrai


def test_sans_releves_valeurs_prudentes():
    assert not modele.ajuster([]).appris
    assert modele.duree_montee_h(modele.Piece(chauffe=0.2), 15, 21, -35, 3) == (3, False)


# ---------------------------------------------------------------- voix
@pytest.mark.parametrize("phrase,slots,attendu", [
    ("je pars", {}, {"action": "depart"}), ("mets le mode absence", {}, {"action": "depart"}),
    ("je suis de retour", {}, {"action": "retour"}), ("bonne nuit", {}, {"action": "scene", "scene": "nuit"}),
    ("reprends le programme", {}, {"action": "programme"}), ("chauffage automatique", {}, {"action": "programme"}),
    ("il fait trop froid dans la chambre", {"piece": "chambre"}, {"action": "ajuster", "piece": "chambre", "delta": 1.0}),
    ("il fait chaud dans le salon", {"piece": "salon"}, {"action": "ajuster", "piece": "salon", "delta": -1.0}),
    ("baisse un peu dans la chambre d'amis", {"piece": "chambre d'amis"}, {"action": "ajuster", "piece": "chambre_d_amis", "delta": -1.0}),
    ("active la scène soir", {"scene": "soir"}, {"action": "scene", "scene": "soir"}),
    ("active le mode disco", {"scene": "disco"}, None),
])
def test_voix(phrase, slots, attendu):
    assert voix.comprendre(phrase, slots, maison()) == attendu


# ---------------------------------------------------------------- sécurité
def test_liste_blanche():
    ha = ClientHA("http://exemple.invalid", "x")
    ha.autoriser(maison())
    async def essais():
        for e, c in (("climate.plancher", 20), ("switch.chauffe_eau", 20), ("climate.salon", 45)):
            with pytest.raises(ErreurHA, match="refusée"):
                await ha.regler(e, c)
    lancer(essais())


def test_acces_et_lien_invitee(banc):
    app, src = banc(maison(sejours=[sejour()]), LUNDI.replace(hour=18))
    src.demo = False                                   # on veut les vraies règles d'accès
    app.maintenant = lambda: src.t
    async def scenario():
        await app.cycle()
        async with TestClient(TestServer(Serveur(app, "secret").web)) as c:
            for ch in ("/api/etat", "/api/config", "/api/journal", "/api/decouverte", "/api/qr/abcdefgh1234"):
                assert (await c.get(ch)).status == 401
            assert (await c.post("/api/action", json={"action": "depart"})).status == 401
            r = await c.get("/api/invite/abcdefgh1234")
            assert r.status == 200 and "salon" not in (await r.text()).lower()
            assert (await (await c.post("/api/invite/abcdefgh1234", json={"consigne": 28})).json())["consigne"] == 23
            assert src.consigne["chambre_d_amis"] == 23
            assert (await c.get("/api/invite/mauvaiscode")).status == 404
            assert (await c.post("/connexion", json={"mot_de_passe": "non"})).status == 403
            assert (await c.post("/connexion", json={"mot_de_passe": "secret"})).status == 200
            assert (await c.get("/api/etat")).status == 200
            assert (await c.post("/api/action", data="action=depart")).status == 415
            src.t = datetime(2027, 1, 30, tzinfo=TZ)
            assert (await c.get("/api/invite/abcdefgh1234")).status == 404
    lancer(scenario())


def test_sans_mot_de_passe_porte_fermee(banc):
    app, src = banc(maison())
    src.demo = False
    app.maintenant = lambda: src.t
    async def scenario():
        async with TestClient(TestServer(Serveur(app, "").web)) as c:
            assert (await c.post("/connexion", json={"mot_de_passe": ""})).status == 403
            assert (await c.get("/api/etat", cookies={"chauffage": "9999999999.x"})).status == 401
    lancer(scenario())


def test_ha_injoignable_puis_revient(banc):
    app, src = banc(maison())
    async def scenario():
        src.panne = True
        await app.cycle()
        assert "injoignable" in app.etat["erreur"]
        src.panne = False
        await app.cycle()
        assert app.etat["erreur"] is None
    lancer(scenario())


# ------------------------------------------------------------------ plan facultatif
def test_plan_facultatif_et_verifie():
    base = {"pieces": [{"id": "salon", "nom": "Salon", "climate": "climate.salon"}]}
    assert config.valider(base)["plan"] == []
    p = config.valider({**base, "plan": [{"piece": "salon", "x": 0, "y": 0, "l": 14, "h": 11}, {"nom": "Couloir", "x": 14, "y": 0, "l": 4, "h": 11},
                                          {"piece": "partie", "x": 0, "y": 0, "l": 5, "h": 5}]})["plan"]
    assert [(x["piece"], x.get("nom")) for x in p] == [("salon", None), (None, "Couloir")]      # une pièce retirée quitte le plan
    assert config.valider({**base, "plan": p})["plan"] == p
    for mauvais in ({"piece": "salon"}, {"x": 0, "y": 0, "l": 5, "h": 5}, {"piece": "salon", "x": 0, "y": 0, "l": 0, "h": 5}, {"piece": "salon", "x": "a", "y": 0, "l": 5, "h": 5}, "salon"):
        with pytest.raises(config.ErreurConfig):
            config.valider({**base, "plan": [mauvais]})


def test_plan_ne_commande_rien():
    """Le plan et la 3D n'ont aucune commande à eux : la carte de la pièce fait tout. Adresses relatives (Home Assistant)."""
    web = Path(config.__file__).parent.parent / "web"
    page = (web / "index.html").read_text(encoding="utf-8")
    assert page.index("web/vue3d.js") < page.index("web/plan.js") < page.index("web/app.js")
    for f in ("plan.js", "vue3d.js"):
        js = (web / f).read_text(encoding="utf-8")
        assert not any(x in js for x in ("fetch(", "api(", "agir(", '"/web', '"/api')), f


def test_version_partout():
    import yaml
    from chauffage import VERSION
    racine = Path(__file__).parent.parent
    assert yaml.safe_load((racine / "chauffage_hilo" / "config.yaml").read_text(encoding="utf-8"))["version"] == VERSION
    assert (racine / "chauffage_hilo" / "CHANGELOG.md").read_text(encoding="utf-8").startswith(f"# {VERSION}")
