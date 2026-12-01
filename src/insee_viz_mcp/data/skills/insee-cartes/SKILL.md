---
name: insee-cartes
description: Carte choroplèthe ou carte en symboles à la manière de l'Insee — choisir la bonne des deux, régler classes, méthode et rampe, traiter les valeurs manquantes. À charger dès qu'une colonne porte un code de département ou de région.
license: MIT
compatibility: Nécessite render_map et render_symbol_map de insee-viz-mcp.
---

# Cartes Insee

## Quand charger ce skill

Dès qu'une colonne porte un code géographique officiel (`75`, `2A`, `971`, `11`…). Le routeur
`recommend_chart` renvoie alors vers une carte, mais il ne distingue pas les deux formes : c'est
ici que ça se décide.

## Choroplèthe ou symboles

- **Taux, densité, part, évolution, indice** → `render_map` (choroplèthe). La couleur porte
  l'intensité, la surface ne dit rien.
- **Volume** (emplois, habitants, euros, logements) → `render_symbol_map`. Une choroplèthe d'un
  effectif brut redessine la carte de la population ; une bulle d'un taux se lit comme si le
  territoire était grand. Les deux erreurs sont symétriques, et les deux se voient.

## Les paramètres qui changent la carte

- `level` : `departement` (96 contours métropolitains, Corse en `2A`/`2B`) ou `region` (13). Se
  déduit des codes ; les DOM ne sont pas dessinés — les codes inconnus reviennent en avertissement,
  donc si le champ les inclut, `meta.champ` doit le dire (« France métropolitaine »).
- `classes` : 4 à 6, défaut 5. Trois classes aplatissent, sept font un dégradé continu illisible.
- `thresholds` : quand la publication d'origine donne ses seuils, **les reprendre** (`classes - 1`
  bornes) plutôt que de laisser l'auto-classement : c'est ce qui rend la carte comparable à
  l'originale et aux éditions précédentes.
- `method` : `quantile` par défaut (chaque classe porte le même nombre de territoires, ce qui
  exagère les écarts dans les zones denses) ; `equal` quand la distribution est régulière ou quand
  des seuils ronds se lisent mieux.
- `decimals` (0 à 2) et `value_suffix` (`%`, ` hab./km²`, ` euros`) : la légende les affiche.
- `ramp` : `blue`, `red`, `green`, `ochre`. Garder celle de la publication quand elle existe, sinon
  `blue`. Une seule rampe par dossier de figures.
- `credit` : laisser le défaut (`©IGN-Insee` dès que la source nomme l'Insee). Ne le surcharger que
  si le producteur est autre.

## Les données

- Une ligne par territoire, **une seule valeur par territoire**, un seul millésime. Deux millésimes
  mélangés dans une carte ne se voient pas : ils se lisent faux.
- `value: null` pour « non disponible » → gris. Jamais `0` : zéro est une valeur, le gris est une
  absence, et c'est la distinction que la légende promet au lecteur.
- Vérifier que tous les codes sont au même niveau : un code région (`11`) dans une carte
  départementale disparaît dans les codes inconnus.
- Normaliser avant de cartographier : `value / population`, `value / superficie`, ou une part.

## Légende et lecture

Les classes se lisent « moins de X », « de X à moins de Y », « Y ou plus », dans l'ordre de la
rampe, avec le gris pour l'absence. La `meta.lecture` nomme les deux extrêmes avec leur valeur :
« La densité va de 12 hab./km² dans la Creuse à 21 000 à Paris. » Pas de « la carte montre de
fortes disparités » : ce n'est pas une lecture, c'est un commentaire.

## Hors périmètre

Commune, EPCI, zoom régional, encart outre-mer : la géométrie livrée est métropolitaine,
départements et régions. Une demande à maille plus fine se refuse, elle ne se bricole pas.
