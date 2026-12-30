# `maison.yaml`

Tout se règle dans l'application. Pour le modifier à la main (ou par Claude) : l'exemple commenté est [`exemples/maison.exemple.yaml`](../exemples/maison.exemple.yaml).

- **Où** : dossier de configuration de l'application dans Home Assistant (`app_configs/…_chauffage_hilo/`, ou `addon_configs/` avant) ; `deploiement/compose/donnees/chauffage/` avec Docker.
- **Après une modification à la main** : redémarrer l'application. Une erreur s'affiche en haut de la page et rien n'est commandé tant qu'elle n'est pas corrigée.
- L'avant-dernière version est gardée dans `maison.precedent.yaml`.
- Mettre les heures entre guillemets : `"06:30"`.

Une scène n'est rien d'autre qu'une température par pièce. Pour qu'une scène ne touche pas à une pièce, ne pas la nommer. Les identifiants `soir`, `nuit` et `absence` servent aux boutons et à la voix : changer leur `nom` est permis, pas leur identifiant.

**Le plan** (`plan`, facultatif) se dessine dans la page. À la main, c'est un rectangle par pièce, dans une unité libre :

```yaml
plan:
  - {piece: salon, x: 0, y: 0, l: 14, h: 11}
  - {nom: Couloir, x: 14, y: 0, l: 4, h: 11}      # sans thermostat : un nom suffit
```
