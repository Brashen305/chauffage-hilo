# D. Un serveur loué

Hilo passe par Internet : Home Assistant n'a pas besoin d'être dans la maison.

**À peser avant** : l'accès au compte Hilo sera enregistré sur ce serveur, chez un hébergeur. Il faut aussi le tenir à jour. Pour quelqu'un qui débute, le boîtier (C) est plus simple.

## Ce qu'il faut

- Un serveur Debian ou Ubuntu, 2 Go de mémoire, 20 Go de disque, au Canada si possible.
- Un compte [Tailscale](https://tailscale.com/) (gratuit pour un usage personnel) : un réseau privé entre le serveur et le téléphone. Rien n'est visible d'Internet.

## Installation

1. Sur le serveur : installer [Docker](https://docs.docker.com/engine/install/) et [Tailscale](https://tailscale.com/download/linux), puis `sudo tailscale up`.
2. Pour que tout redémarre bien avec le serveur :
   ```
   echo 'net.ipv4.ip_nonlocal_bind=1' | sudo tee /etc/sysctl.d/90-chauffage.conf && sudo sysctl --system
   ```
3. Télécharger le dépôt et lancer :
   ```
   git clone https://github.com/Brashen305/chauffage-hilo
   cd chauffage-hilo/deploiement/compose
   ./installer.sh
   ```
4. Suivre ce qui s'affiche : compte Home Assistant, connexion à Hilo, jeton, puis `./installer.sh jeton`.
5. Installer Tailscale sur le téléphone, puis ouvrir `http://<adresse Tailscale>:8099`.

Mise à jour, une fois par mois : `./installer.sh maj`. Sauvegarde : copier le dossier `donnees/` ailleurs.

## Limites

- **Lien de l'invitée** : il ne s'ouvre que sur un appareil relié au réseau Tailscale. Sinon, elle règle son thermostat au mur, et c'est respecté.
- **Absence automatique** : l'application Home Assistant du téléphone doit pouvoir joindre le serveur, donc Tailscale reste allumé.

Le même script marche sur un ordinateur Linux à la maison : `ADRESSE=192.168.x.x ./installer.sh`.
