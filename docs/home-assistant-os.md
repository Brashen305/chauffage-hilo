# B et C. Home Assistant à la maison

## 1. Le boîtier

**C. Home Assistant Green** : le brancher au courant et au routeur avec le câble réseau. C'est tout. Passer à l'étape 2.

**B. Vieil ordinateur** : [guide officiel](https://www.home-assistant.io/installation/generic-x86-64/).
- Processeur Intel ou AMD 64 bits, démarrage UEFI, disque de 32 Go ou plus, câble réseau.
- **Tout le contenu du disque est effacé.** Copier ailleurs ce qui compte avant de commencer.
- Dans le BIOS : UEFI activé, Secure Boot désactivé. Si l'option existe, redémarrage automatique après une panne de courant.
- Un portable convient, couvercle ouvert.

## 2. Home Assistant

1. Ouvrir http://homeassistant.local (sinon http://homeassistant.local:8123) et créer le compte. Bien placer la maison sur la carte : la météo en dépend.
2. Installer l'application **Home Assistant** sur le téléphone, avec la localisation si on veut l'absence automatique.

## 3. L'intégration Hilo

1. Installer HACS : [guide officiel](https://hacs.xyz/docs/use/download/download/), onglet « OS ». Il demande un compte GitHub gratuit.
2. Dans HACS, chercher **Hilo**, télécharger, redémarrer Home Assistant.
3. Paramètres > Appareils et services > Ajouter une intégration > **Hilo**. Se connecter sur la page de Hilo.
4. Vérifier que les thermostats affichent une température.
5. Dans les options de l'intégration, garder l'intervalle par défaut (300 s).

## 4. Chauffage Hilo

1. Paramètres > Applications (« Modules complémentaires » dans les versions plus anciennes) > boutique > menu ⋮ > **Dépôts**.
2. Coller `https://github.com/Brashen305/chauffage-hilo`.
3. Installer **Chauffage Hilo** (quelques minutes : l'image se construit sur place), démarrer, activer « Afficher dans la barre latérale ».
4. Ouvrir **Chauffage**, cocher les pièces, donner les heures.

## 5. Après une journée d'observation

1. Réglages > **Automatique** ou **Scènes**.
2. Dans l'application Hilo, mettre les scènes **programmées** en pause. Ne pas les supprimer : elles servent de secours, et à la voix.
3. Réglages > Avis au téléphone : choisir le sien (défis, pièce froide, thermostat muet).

## Hors de la maison

Deux façons sûres : [Home Assistant Cloud](https://www.nabucasa.com/) (payant, le plus simple) ou l'application Tailscale de la boutique (gratuite). Ne pas ouvrir de port sur le routeur.
