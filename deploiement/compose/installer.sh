#!/usr/bin/env bash
# Installe Home Assistant et Chauffage Hilo avec Docker.
#   ./installer.sh            première installation (Home Assistant + intégration Hilo)
#   ./installer.sh jeton      ajoute le jeton de Home Assistant, puis démarre l'application
#   ./installer.sh maj        met tout à jour
set -euo pipefail
cd "$(dirname "$0")"
dire() { printf '\n%s\n' "$*"; }
command -v docker >/dev/null || { dire "Docker manque. Voir https://docs.docker.com/engine/install/ puis relancer."; exit 1; }
docker compose version >/dev/null 2>&1 || { dire "Le module « docker compose » manque."; exit 1; }

mettre() {  # mettre CLE VALEUR dans .env (lisible par toi seul)
  touch .env; chmod 600 .env
  local tmp; tmp=$(mktemp .env.XXXXXX); chmod 600 "$tmp"
  grep -v "^$1=" .env > "$tmp" || true
  printf '%s=%s\n' "$1" "$2" >> "$tmp"
  mv "$tmp" .env
}

hilo() {  # intégration Hilo (non officielle), dernière version publiée
  local tag tmp
  tag=$(curl -fsSL https://api.github.com/repos/dvd-dev/hilo/releases/latest | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')
  [ -n "$tag" ] || { dire "Version de l'intégration Hilo introuvable."; exit 1; }
  tmp=$(mktemp -d)
  curl -fsSL "https://github.com/dvd-dev/hilo/archive/refs/tags/$tag.tar.gz" | tar -xz -C "$tmp" --strip-components=1
  docker compose cp "$tmp/custom_components" homeassistant:/config/
  rm -rf "$tmp"
  docker compose restart homeassistant
  dire "Intégration Hilo $tag installée."
}

case "${1:-}" in
  "")
    if ! grep -q '^ADRESSE=' .env 2>/dev/null; then
      a=$(command -v tailscale >/dev/null && tailscale ip -4 2>/dev/null | head -1 || true)
      if [ -z "$a" ]; then
        dire "Tailscale n'est pas connecté. C'est lui qui garde Home Assistant hors d'Internet : https://tailscale.com/download/linux"
        dire "(Sur un ordinateur à la maison, on peut aussi donner son adresse locale : ADRESSE=192.168.x.x ./installer.sh)"
        a="${ADRESSE:-}"; [ -n "$a" ] || exit 1
      fi
      case "$a" in 0.0.0.0|::|"") dire "Adresse refusée : tout Internet verrait Home Assistant."; exit 1;; esac
      mettre ADRESSE "$a"
    fi
    grep -q '^MOT_DE_PASSE=' .env || mettre MOT_DE_PASSE "$(head -c 18 /dev/urandom | base64 | tr -d '/+=')"
    docker compose up -d homeassistant
    dire "Démarrage de Home Assistant…"; sleep 20
    hilo
    adr=$(sed -n 's/^ADRESSE=//p' .env)
    dire "Ensuite, dans le navigateur (avec Tailscale allumé) : http://$adr:8123
  1. Créer ton compte Home Assistant.
  2. Paramètres > Appareils et services > Ajouter une intégration > Hilo, et te connecter sur la page de Hilo.
     Si une page My Home Assistant demande l'adresse : http://$adr:8123
  3. Ton profil (en bas à gauche) > Sécurité > Jetons d'accès de longue durée > Créer un jeton, nommé Chauffage.
  4. Revenir ici : ./installer.sh jeton";;
  jeton)
    printf 'Coller le jeton (il ne s'"'"'affiche pas), puis Entrée : '; read -rs j; echo
    [ "${#j}" -gt 100 ] || { dire "Ça ne ressemble pas à un jeton de Home Assistant."; exit 1; }
    mettre HA_TOKEN "$j"
    docker compose up -d --build chauffage
    dire "Application : http://$(sed -n 's/^ADRESSE=//p' .env):8099"
    dire "Le mot de passe est dans deploiement/compose/.env, ligne MOT_DE_PASSE.";;
  maj)
    git -C ../.. pull --ff-only
    docker compose pull homeassistant
    docker compose up -d --build
    sleep 20; hilo;;
  *) sed -n '2,6p' "$0"; exit 1;;
esac
