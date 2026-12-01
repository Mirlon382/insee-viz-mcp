# Choisir la bonne figure

Sept formes, pas une de plus. La forme découle de la structure des données, jamais du goût — et
chaque forme ci-dessous est une forme qu'Insee publie réellement, avec le nombre de figures observé
dans un échantillon de 232 figures tirées de 116 publications (chaque figure de insee.fr est un spec
Highcharts servi en XML ; `hc_series_types` et `hc_type` donnent la forme exacte).

| Ce que contiennent les données | Figure | Outil | Part de l'échantillon |
|---|---|---|---|
| Un indicateur + un code géographique | Carte choroplèthe | `render_map` | 17 % (40) |
| Un volume + un code géographique | Carte en symboles | `render_symbol_map` | 4 % (9) |
| Un indicateur + une catégorie | Barres classées | `render_bars` | 21 % (48, dont 14 empilées) |
| Des composantes d'un tout + une catégorie | Barres ou colonnes empilées (`stacking`) | `render_bars` | 18 % (41, dont 12 empilées) |
| Un indicateur + une période | Courbe | `render_line` | 23 % (53) |
| Des composantes + un total, deux unités | Colonnes et courbe, second axe | `render_combo` | 12 % (27 combos, dont 18 colonnes+courbe) |
| Deux variables numériques | Nuage de points | `render_scatter` | 7 % (16, dont 9 en superposition) |

## Règles de décision

1. **Géographie d'abord.** Dès qu'une colonne porte un code officiel (01, 2A, 75, 11…), c'est une
   carte. Un **taux, une densité, une part** → choroplèthe. Un **volume** (emplois, habitants,
   euros) → carte en symboles : une choroplèthe d'un effectif brut ne fait que redessiner la carte
   de la population.
2. **Temps ensuite.** Une colonne de dates ou de périodes ordonnées → courbe. Une seule date → pas
   de courbe, un tableau.
3. **Composantes.** Si les séries sont les parties d'un tout (structure, répartition, poids), c'est
   **empilé** (`stacking='normal'`, ou `'percent'` pour des parts). Le côte-à-côte répond à une
   autre question : « laquelle est la plus grande ? », pas « quelle est la structure ? ».
4. **Total et composantes ensemble.** Composantes en colonnes empilées et total en courbe : les deux
   unités diffèrent (points de contribution et %), donc **second axe** (`render_combo`).
5. **Deux variables numériques** → nuage de points. Une corrélation ne se lit pas dans un tableau
   trié, et une moyenne par catégorie détruit l'information qu'on cherche.
6. **Catégories seules** → barres horizontales, triées par valeur décroissante, valeur imprimée au
   bout. Au-delà de 14 catégories : regrouper les plus petites dans « Autres ».
7. **Une seule valeur** → pas de figure. Un chiffre se dit dans une phrase.

## Nombre de séries

Insee ne plafonne pas à deux ou trois séries : **47 % des figures de l'échantillon portent quatre
séries ou plus**, 28 % en portent cinq ou plus, et le maximum observé est neuf. La limite utile est
la lisibilité, pas un nombre : la légende se replie sur plusieurs lignes, les étiquettes de fin sont
poussées pour ne pas se chevaucher, et chaque série prend une couleur de la palette dans l'ordre.

## Interdits

- Camembert, donut, 3D, ombres, dégradés décoratifs. **Zéro camembert sur 232 figures** : des barres
  classées montrent les mêmes parts et se comparent exactement.
- Radar / polaire : 2 figures sur 232, et le format ne se lit pas sans apprentissage.
- Axe tronqué sur des barres (les barres partent toujours de zéro). Une courbe peut partir d'une
  valeur ronde quand l'unité est un indice ou un taux dont le zéro ne porte aucune information.
- Plus de neuf séries, et une deuxième marque (courbe sur colonnes) sans second axe explicite.
- Titre label (« Graphique 1 ») au lieu d'une phrase qui énonce le résultat.
- Une carte de commune ou d'EPCI : la géométrie livrée est métropolitaine, départements et régions.

## Bloc éditorial obligatoire

Toute figure Insee porte, sous le graphique, dans cet ordre :

- **Lecture** : une phrase factuelle avec une valeur (« En 2025, les habitants des communes à habitat
  dispersé mettent en moyenne 8,1 minutes… »).
- **Champ** : périmètre géographique et population (« France hors Mayotte, communes. »).
- **Note** : précision méthodologique éventuelle.
- **Source** : producteur + opération + millésime (« Insee, base permanente des équipements (BPE)
  2025. »).

Le titre énonce le résultat, pas la variable. L'unité est affichée sous le titre (« en % », « en
minutes », « indice base 100 en 2010 »), et l'unité de l'axe est rappelée à son extrémité
(« évolution en % » à gauche, « contributions en points » à droite).

## Nombre et typographie

- Séparateur de milliers : espace fine insécable (`1 813 800`).
- Virgule décimale (`45,8`), pas de point.
- Pas de zéro inutile (`40`, pas `40,0`) sur les axes.

## Couleurs et cartes

- Palette catégorielle : `#174695` bleu, `#FB5A5A` rouge, `#268DFF` bleu clair, `#BF8101` ocre,
  `#949494` gris, `#26A44B` vert — l'ordre de fréquence observé dans les `hc_colors` publiés.
- Cartes : 4 à 5 classes (6 au maximum observé), seuils de la publication quand elle les donne,
  libellés `moins de X` / `de X à moins de Y` / `Y ou plus`, rampe séquentielle dans une des quatre
  teintes, frontières blanches, gris pour « non disponible », crédit `©IGN-Insee`.
- Légende en haut, centrée, horizontale, repliée par ligne ; pas de marques de graduation, grille
  horizontale seulement.

## Workflow

Il n'y a pas d'outil de routage : la forme se lit dans la table ci-dessus, et cette table est celle
des figures qu'Insee publie.

1. Trouver la ligne qui décrit les données → la forme et l'outil.
2. Appeler cet outil, avec `meta.title`, `meta.source`, `meta.unit` remplis, et si possible
   `meta.lecture` / `meta.champ`.
3. Répondre avec la figure, son bloc Lecture / Champ / Source, et le lien de téléchargement renvoyé
   par l'outil. Ne jamais citer un chiffre absent des données.
