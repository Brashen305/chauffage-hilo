"""Démarrage : `python -m chauffage`. Réglages par variables d'environnement (ou le fichier d’options de Home Assistant)."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
from pathlib import Path

from aiohttp import web

from . import VERSION
from .appli import Application
from .serveur import Serveur


async def principal() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    module = bool(os.environ.get("SUPERVISOR_TOKEN"))
    options = {}
    if module and Path("/data/options.json").is_file():
        options = json.loads(Path("/data/options.json").read_text())
    demo = os.environ.get("DEMO", "").lower() in ("1", "oui", "true") or bool(options.get("demo"))
    dossier = Path(os.environ.get("DOSSIER_DONNEES") or ("/config" if module else "donnees"))
    if demo:
        from .demo import MaisonDemo
        source, dossier = MaisonDemo(vitesse=float(os.environ.get("DEMO_VITESSE", "1"))), dossier / "demo"
    else:
        from .ha import ClientHA
        source = ClientHA("http://supervisor/core" if module else os.environ.get("HA_URL", "http://homeassistant.local:8123"),
                          os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("HA_TOKEN", ""))
    appli = Application(source, dossier)
    serveur = Serveur(appli, options.get("mot_de_passe") or os.environ.get("MOT_DE_PASSE", ""), module)
    lanceur = web.AppRunner(serveur.web)
    await lanceur.setup()
    await web.TCPSite(lanceur, os.environ.get("HOTE", "0.0.0.0"), int(os.environ.get("PORT", "8099"))).start()
    logging.info("Chauffage Hilo %s%s, données dans %s", VERSION, " (démo)" if demo else "", dossier)
    fin = asyncio.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        try:
            asyncio.get_running_loop().add_signal_handler(s, fin.set)
        except NotImplementedError:                    # Windows
            pass
    taches = [asyncio.create_task(appli.boucle()), asyncio.create_task(appli.boucle_voix())]
    try:
        await fin.wait()
    finally:
        for x in taches:
            x.cancel()
        await lanceur.cleanup()
        await source.fermer()


if __name__ == "__main__":
    asyncio.run(principal())
