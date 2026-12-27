# Dépannage

| Problème | À faire |
|---|---|
| « Home Assistant injoignable » | Ouvrir Home Assistant. S'il répond, redémarrer l'application. |
| « Jeton refusé » (Docker) | Créer un nouveau jeton, puis `./installer.sh jeton`. |
| Aucun thermostat trouvé | Paramètres > Appareils et services > Hilo : se reconnecter. Vérifier que l'application Hilo du téléphone voit les thermostats. |
| Une pièce est « Muet » | Attendre 15 minutes. Sinon, débrancher et rebrancher la passerelle Hilo. |
| La température change toute seule | Une scène programmée est encore active dans l'application Hilo. |
| Rien ne se passe | Mode Observation, ou défi en cours : regarder le haut de la page. |
| Une pièce n'est pas chaude à l'heure | Normal les premiers jours (apprentissage). Ensuite, augmenter `anticipation_max_h`, ou la plinthe est trop petite pour ce froid. |
| « consigne non envoyée » pendant un défi | L'intégration Hilo verrouille les thermostats pendant les défis : voir [invitée](invitee.md). |
| La voix ne comprend pas | Lire le journal de l'application : la phrase entendue y est. |
| Le lien de l'invitée ne s'ouvre pas | Elle doit être sur le Wi-Fi de la maison. Onglet Invitée > Changer l'adresse : mettre l'adresse IP du boîtier, `http://192.168.x.x:8099`. |

**Tout arrêter** : Réglages > Observation, puis réactiver les scènes dans l'application Hilo. Les thermostats restent à leur dernière consigne.
