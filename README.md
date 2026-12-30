# Chauffage Hilo

Une seule interface pour des thermostats Hilo : des **scènes**, un **programme** qui part d'avance quand il fait froid, les **défis** gérés tout seuls, une **invitée** qui règle sa chambre, et la **voix**.

Tiré d'une installation personnelle qui tourne depuis décembre 2026 à Québec, simplifiée : ni thermopompe, ni plancher chauffant, ni serveur compliqué. Projet personnel, sans lien avec Hilo ni Hydro-Québec.

## Le plus simple : le demander à Claude

Donner ce dépôt à Claude (l'adresse, ou le .zip téléchargé et joint), avec ce message :

> Lis d'abord CLAUDE.md dans ce dépôt, puis aide-moi à installer Chauffage Hilo chez moi. Pose-moi les questions qu'il te faut, une à la fois, et explique sans jargon.

## Quatre façons de l'utiliser

| | Ce qu'il faut | Ce que ça fait | Guide |
|---|---|---|---|
| **A. Sans appareil** | Rien | Scènes programmées dans l'application Hilo, voix par Google ou Alexa. Pas d'ajustement automatique à la météo. | [sans-appareil](docs/sans-appareil.md) |
| **B. Un vieil ordinateur** | Un PC 64 bits qu'on peut **effacer** et laisser allumé | Tout | [home-assistant-os](docs/home-assistant-os.md) |
| **C. Home Assistant Green** | Un petit boîtier (environ 360 à 400 $ au Canada en décembre 2026) | Tout, avec le moins d'installation | [home-assistant-os](docs/home-assistant-os.md) |
| **D. Un serveur loué** | Un petit serveur Linux (2 Go de mémoire), payé au mois | Tout, sans rien à la maison | [serveur-loue](docs/serveur-loue.md) |

**On peut commencer par A ce soir** et passer à B, C ou D plus tard : les scènes portent les mêmes noms.

Un mini-serveur maison existant convient aussi (Proxmox, NAS, le MSI de l'installation d'origine) : y créer une machine Home Assistant OS et suivre le guide B, ou utiliser Docker comme en D.

## Ce que fait l'application (B, C et D)

- **Trois modes.** *Observation* : elle regarde et apprend, sans rien commander. *Automatique* : elle suit le programme. *Scènes* : rien ne change tout seul, tu choisis la scène au doigt ou à la voix.
- **Météo.** « 17 h » veut dire chaud à 17 h. L'application apprend la vitesse de chauffe de chaque pièce et part plus tôt quand il fait plus froid (3 h d'avance au plus).
- **Défis Hilo.** Elle ne touche à rien pendant un défi, puis remet le programme.
- **Invitée.** Dates, températures de jour et de nuit, et un code QR pour régler sa chambre, sans accès au reste.
- **Réglages à la main respectés.** Au mur, dans Hilo, par Google ou Alexa : ça tient jusqu'au prochain changement du programme.
- **Plan et 3D, si on veut.** On place ses pièces au doigt, et elles apparaissent en relief : voir [plan](docs/plan.md).
- **Voix.** « Je pars », « bonne nuit », « il fait froid dans la chambre » : voir [voix](docs/voix.md).

**Elle ne commande que les thermostats cochés**, entre 5 et 28 °C. Jamais le chauffe-eau, jamais un interrupteur.

## Essayer sans rien brancher

```
cd chauffage_hilo/app
pip install -r requirements.txt
DEMO=1 python -m chauffage
```

Puis http://localhost:8099 : une maison imaginaire. Sous Windows (PowerShell) : `$env:DEMO=1; python -m chauffage`.

## À savoir avant de commencer

- Le lien avec Hilo passe par une [intégration non officielle](https://github.com/dvd-dev/hilo). Si Hilo change quelque chose, elle peut casser. Les thermostats gardent alors leur dernière consigne et l'application Hilo marche toujours.
- Le projet a été testé avec un vrai Home Assistant et des thermostats **simulés**. La première journée avec de vrais thermostats Hilo se fait donc en mode Observation.

## Tous les guides

[Sans appareil](docs/sans-appareil.md) · [Home Assistant OS](docs/home-assistant-os.md) · [Serveur loué](docs/serveur-loue.md) · [Voix](docs/voix.md) · [Invitée](docs/invitee.md) · [Plan et 3D](docs/plan.md) · [Configuration](docs/configuration.md) · [Leçons apprises](docs/lecons.md) · [Dépannage](docs/depannage.md)
