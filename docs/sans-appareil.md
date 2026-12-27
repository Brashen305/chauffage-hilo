# A. Sans aucun appareil

Hilo sait déjà programmer des scènes et les lancer à la voix. Ce qui manque, c'est un bon plan : la page [`sans-mini-pc/index.html`](../sans-mini-pc/index.html) le fait.

1. Télécharger ce fichier et l'ouvrir dans un navigateur, de préférence sur un ordinateur.
2. Entrer les pièces et les heures. La page donne cinq scènes (Matin, Journée, Confort, Nuit, Absence) avec leurs températures et leurs heures.
3. Les recopier une fois dans l'application Hilo.
4. Associer le compte Hilo à Google Home ou Alexa ([guide de Hilo](https://www.hiloenergie.com/fr-ca/blogue/articles/idees-de-commandes-vocales-alexa-google-assistant/)).

**Invitée** : cocher la case, choisir sa chambre, puis modifier les scènes dans Hilo. Décocher et remettre les anciennes valeurs à son départ.

**Grand froid** : le bouton « Voir demain » dit s'il vaut mieux lancer une scène plus tôt.

## Ce que ça ne fait pas

- L'heure ne bouge pas toute seule avec la météo.
- Pas de lien pour l'invitée ni d'absence automatique.

## Pourquoi pas de lien direct avec les scènes de Hilo ?

L'intégration non officielle commande les thermostats, mais pas les scènes de l'application Hilo : elles se créent à la main. Une tâche planifiée gratuite (GitHub Actions, par exemple) pourrait régler les thermostats sans appareil, mais il faudrait y déposer l'accès au compte Hilo, et une tâche en retard laisserait la maison froide. Ce n'est donc pas proposé ici.
