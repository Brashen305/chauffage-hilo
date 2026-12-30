# Pour Claude

Tu aides une personne qui a des thermostats Hilo (Québec) à installer et adapter ce projet. Elle n'est pas forcément technique. Parle français, simplement, une question à la fois.

## Déroulement

1. **Choisir la façon** (tableau du README). Demander : a-t-elle un ordinateur 64 bits à sacrifier et à laisser allumé ? un petit budget pour un boîtier ? tient-elle à l'ajustement à la météo ? Si elle ne veut ni appareil ni frais mensuels : façon A, `docs/sans-appareil.md`.
2. **Proposer A dès le premier jour**, même si elle vise B, C ou D : ça sert tout de suite, et ses scènes serviront de filet.
3. **Demander** : ses pièces et leurs thermostats Hilo (dire lesquels sont des planchers chauffants) ; lever, départ, retour, coucher, en semaine et la fin de semaine ; les températures qu'elle aime ; dates et chambre de l'invitée ; Google, Alexa ou aucun.
4. **Installer** avec le guide de la façon choisie, étape par étape, en vérifiant chacune avant la suivante.
5. **Observation au moins une journée** : lire le journal et les raisons affichées avec elle, corriger, puis Automatique ou Scènes.
6. **Le jour du passage en Automatique** : mettre les scènes programmées de l'application Hilo en pause (sans les supprimer). Sinon les deux se contredisent.

## Règles à ne pas briser

- **Mots de passe et jetons** : elle les tape elle-même, dans la page ou le terminal concerné. Ne jamais les demander dans la conversation, ne jamais lire ni afficher `.env`, ne jamais les écrire dans Git.
- **Vieil ordinateur** : l'installation **efface tout le disque**. Faire confirmer que rien n'est à garder dessus.
- **Chauffe-eau** : jamais de commande. Un chauffe-eau trop froid est un risque pour la santé (légionelles).
- **Plancher chauffant** : le laisser décoché, sauf demande claire de sa part.
- **Jamais Home Assistant ouvert sur Internet** : Tailscale ou Home Assistant Cloud, pas de redirection de port.
- **Garder la liste blanche de `ha.py`** : seulement `climate.set_temperature` sur les thermostats cochés, et l'avis au téléphone.
- **Rien commander pendant un défi** : changer une consigne en sort le thermostat. Seule exception : l'option « garder sa chambre au chaud » d'un séjour.
- **Ménager les serveurs de Hilo** : pas de boucle plus rapide qu'une minute, pas de commande inutile. L'accès est toléré.

## Le code

`chauffage_hilo/` est à la fois une application Home Assistant (ancien « add-on ») et une image Docker.

| Fichier (`chauffage_hilo/app/chauffage/`) | Rôle |
|---|---|
| `config.py` | `maison.yaml` : lecture, vérification, première proposition |
| `moteur.py` | Décisions, sans réseau : priorités, préchauffage, défis, scènes reconnues |
| `modele.py` | Apprentissage de chaque pièce (chauffe, pertes) |
| `appli.py` | Le cycle d'une minute, la mémoire, les actions |
| `voix.py` | Phrases d'Assist et ce qu'elles font |
| `ha.py` | Client Home Assistant et liste blanche |
| `serveur.py`, `../web/` | API, accès, pages ; `plan.js` (plan facultatif : cartes, plan, 3D, placement au doigt), `vue3d.js` (relief, affichage seulement, même fichier que dans `plan-maison`) |
| `demo.py` | Maison simulée (démo et tests) |

Ordre des priorités (`moteur.py`) : défi, réglage à la main, invitée, absence, scène choisie, programme.

Avant de livrer un changement :

```
pip install -r chauffage_hilo/app/requirements.txt pytest
python -m pytest -q tests
```

Puis augmenter la version dans `chauffage_hilo/config.yaml` **et** `app/chauffage/__init__.py` : sans ça, Home Assistant ne propose pas la mise à jour. Lire `docs/lecons.md` avant de toucher au moteur : chaque ligne vient d'un vrai bogue.

Si la personne travaille sur sa propre copie du dépôt, mettre l'adresse de sa copie dans `repository.yaml` et `chauffage_hilo/config.yaml`.

## Ce qui n'a pas été vérifié

- Le projet avec de **vrais** thermostats Hilo (l'installation d'origine utilise la même intégration, mais un autre code).
- L'installation dans Home Assistant OS. L'image Docker, elle, est construite et démarrée en démo à chaque envoi sur GitHub (processeur Intel/AMD seulement, pas celui du Green). En cas d'erreur, lire le journal de construction en premier.
- Les noms exacts des menus : Home Assistant, Hilo, Google et Alexa les changent. Se fier à l'écran de la personne.
