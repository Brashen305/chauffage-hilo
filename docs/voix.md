# La voix

## Google Home ou Alexa (toutes les façons, sans abonnement)

Associer le compte **Hilo** dans l'application Google Home ou Alexa, puis :

- « Règle la température du salon à 21 degrés »
- « Active Nuit », « Active Absence » : une scène de l'application Hilo.

**L'application comprend ces changements.** Une pièce réglée à la voix garde sa température jusqu'au prochain changement du programme. Si une scène Hilo a **exactement les mêmes températures** qu'une scène de l'application, elle est reconnue : « Active Absence » lance donc la vraie absence, qui tient jusqu'au retour. Il faut compter jusqu'à quelques minutes pour que ça apparaisse.

Dans Google Home ou Alexa, une **routine** permet sa propre phrase (« je pars ») qui lance la scène.

## Assist, dans Home Assistant (façons B, C et D)

Les phrases marchent dès que l'application tourne, sans rien configurer :

| Dire | Effet |
|---|---|
| « Je pars », « mets le mode absence » | Absence |
| « Je suis de retour », « je rentre » | Le chauffage reprend |
| « Bonne nuit » | Scène Nuit |
| « Active la scène confort », « lance le mode matin » | Cette scène |
| « Il fait froid dans la chambre » | 1 degré de plus |
| « Il fait chaud dans le salon » | 1 degré de moins |
| « Reprends le programme » | Annule scènes et réglages à la main |
| « Règle la température du salon à 21 degrés » | Fonction normale d'Assist |

Pour s'en servir : l'icône Assist de l'application Home Assistant sur le téléphone (en français), ou un petit appareil comme Home Assistant Voice. La reconnaissance vocale demande Home Assistant Cloud ou une reconnaissance locale (Speech-to-Phrase, gratuite et légère ; il faut y ajouter les phrases ci-dessus). À l'écrit, tout marche tout de suite.

Assist répond « Terminé » sans détail. L'application affiche ce qui a été compris dans son journal.

Pour un surnom de pièce (« le vivoir »), ajouter un `alias` dans `maison.yaml`.
