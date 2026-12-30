# Leçons apprises

Des semaines d'essais sur l'installation d'origine, pour ne pas les refaire.

## Hilo

- **Pendant un défi, ne rien toucher.** Une consigne changée fait sortir le thermostat du défi.
- **Hors défi, le capteur vaut `off`**, `scheduled` ou `completed`. Ce ne sont pas des phases. Les avoir prises pour un défi en cours a déjà désactivé la moitié de l'application, sans aucune erreur visible.
- **Après un défi, Hilo remet ses propres consignes.** Attendre un quart d'heure avant d'y voir un réglage fait à la main.
- **Les thermostats arrondissent au demi-degré.** Une pièce stable semble immobile, puis saute d'un coup. Mesurer sur 30 minutes, et ne pas revenir en arrière quand la lecture gagne un demi-degré pendant un préchauffage.
- **Le nuage prend parfois deux minutes** à refléter une consigne. Ne pas la renvoyer tout de suite, ni conclure que quelqu'un l'a changée.
- **Des coupures de quelques minutes arrivent** (passerelle, nuage). Elles se règlent seules : attendre une heure avant d'alerter.
- **Deux programmes en même temps se battent.** Mettre les scènes programmées de Hilo en pause.
- Le compteur est lu presque en direct par Hilo : utile pour voir ce que chauffe vraiment la maison.

## La maison

- **Une invitée attendue demain n'est pas une invitée présente.** Compter le séjour dès la veille bloquait le mode absence toute une soirée.
- **« Je pars » se touche souvent avant de sortir.** Le téléphone est encore à la maison : ne pas annuler l'absence pour ça.
- **Position inconnue n'est pas absent.** Un téléphone éteint ne doit pas refroidir la maison.
- **Respecter le mur.** Si l'application défait ce que quelqu'un vient de régler, on cesse de lui faire confiance.
- **Un séjour fini doit se voir.** Le chauffage s'arrêtait à l'heure du départ, mais la page affichait encore l'invité : on a cru à une panne.
- **Un bouton « Enregistrer ».** Sans lui, une valeur touchée par erreur s'applique tout de suite.
- **Toujours dire pourquoi.** « préchauffage pour 17 h (1 h 20 d'avance, −18 °C dehors) » évite la plupart des questions.
- **Observer d'abord.** Une journée sans rien commander montre les erreurs sans avoir froid.

## L'installation

- Machine virtuelle sur un ordinateur de tous les jours : essayé, Home Assistant a figé une bonne partie d'une nuit. Un appareil dédié règle ça.
- Câble réseau plutôt que Wi-Fi pour le boîtier.
- Faire une sauvegarde de Home Assistant **hors** du boîtier, et la tester une fois.
- Attendre quelques jours avant d'installer les grosses mises à jour, et jamais avant une vague de froid ou un voyage.
