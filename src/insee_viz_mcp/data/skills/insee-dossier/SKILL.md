---
name: insee-dossier
description: Produire un jeu cohérent de 2 à 6 figures Insee pour un même propos — plan, ordre de lecture, numérotation, unités et légendes tenues d'une figure à l'autre. À charger quand la demande porte sur plusieurs figures et pas sur une seule.
license: MIT
compatibility: Nécessite les outils de rendu de insee-viz-mcp ; suppose insee-figure chargé pour la grammaire.
---

# Dossier de figures

## Quand charger ce skill

Quand la demande porte sur **plusieurs** figures destinées au même texte : un article, une note,
un « comme dans Insee Première », une présentation. Une figure seule relève de `insee-figure`.

## Le plan d'abord

Écrire le plan **avant** le premier rendu, en clair pour l'utilisateur : une ligne par figure,
`question → forme → donnée`. Deux à six figures. Si une ligne n'a pas de question propre, elle
n'existe pas — un dossier n'est pas une collection de graphiques sur le même sujet.

L'ordre est argumentatif, pas chronologique :

1. la vue d'ensemble (le niveau, l'ampleur) ;
2. la structure ou la répartition (qui, quoi) ;
3. la géographie, si la donnée est localisée ;
4. le détail qui porte la thèse (évolution, écart, corrélation).

## Ce que le dossier doit tenir d'une figure à l'autre

- `meta.number` : `1`, `2`, `3`… dans l'ordre du plan. La numérotation est la seule chose qui
  fasse un dossier d'une suite de figures.
- `meta.champ` : identique partout, sauf raison explicite (une carte métropole, un total France
  entière) — et dans ce cas la différence se dit dans le `champ`, pas dans une note de bas de page.
- `meta.source` : la même opération et le même millésime pour toutes les figures d'un même bloc.
  Deux millésimes dans un dossier se lisent comme une évolution qui n'existe pas.
- Unités et `decimals` : identiques entre figures comparables. Un « en % » ici et un « en points »
  là, sur le même indicateur, est une faute.
- Cartes : même `level` et même `ramp` pour toutes celles du dossier ; les seuils ne changent pas
  d'une carte à l'autre si elles montrent la même variable à deux dates.

## Ce que le serveur ne fait pas

Il n'a **aucun état** entre deux appels : ni charte de dossier, ni vérification croisée, ni
numérotation automatique. La cohérence est tenue par toi, figure après figure — c'est exactement
le travail que ce skill décrit. En revanche le rendu est déterministe : mêmes arguments, même
figure, donc un dossier se rejoue et se corrige sans surprise.

Ne jamais fusionner deux questions dans une figure pour « gagner de la place » : deux unités non
liées dans une même figure demandent un second axe explicite (`render_combo`), pas un empilement.

## Relecture avant de rendre la main

1. Chaque `lecture` cite une valeur présente dans les données de **sa** figure.
2. Aucun titre ne répète le précédent ; chaque titre énonce un résultat différent.
3. Deux figures ne répondent pas à la même question sous deux formes.
4. Les totaux et les composantes ne sont pas dans deux figures séparées : c'est un `render_combo`.
5. Le nombre de séries et de catégories reste dans les limites de la doctrine (≤ 9 séries, ≤ 14
   barres) à chaque figure, pas seulement en moyenne.

## Sortie

Après chaque figure : son bloc Lecture / Champ / Source et son lien. À la fin, le sommaire
numéroté des figures avec `page_url` — c'est ce que l'utilisateur colle dans son document.
