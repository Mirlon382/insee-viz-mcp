---
name: insee-figure
description: Construire une figure conforme à la grammaire Insee — choisir la forme à partir de la structure des données, remplir le bloc éditorial, refuser ce qui n'est pas une figure. À charger avant tout appel à render_bars, render_line, render_map, render_symbol_map, render_combo ou render_scatter.
license: MIT
compatibility: Nécessite les outils de rendu de insee-viz-mcp ; le viewer MCP Apps est optionnel.
---

# Figure Insee

## Quand charger ce skill

Dès qu'une réponse doit contenir un graphique, une carte ou un nuage de points. Jamais pour un
chiffre seul : une valeur se dit dans une phrase, pas dans une figure à une barre.

## Les quatre étapes

Il n'y a pas d'outil de routage : la table de `references/doctrine.md` est la décision, et c'est
celle des figures qu'Insee publie.

1. Trouver la ligne de cette table qui décrit les données — géographie, temps, catégories, deux
   numériques, parties d'un tout : elle nomme la forme et l'outil.
2. Appeler cet outil avec les lignes de données et `meta`.
3. Remplir `meta.title` (une phrase qui énonce le résultat, sans point final), `meta.source`
   (producteur, opération, millésime) et `meta.unit` (`en %`, `en minutes`, `indice base 100 en
   2010`). Ajouter `meta.lecture`, `meta.champ` et `meta.note` quand ils sont connus : la figure
   les imprime sous le graphique.
4. Répondre avec la figure, son bloc Lecture / Champ / Source, et le lien renvoyé par l'outil
   (`urls`, `page_url`). Ne citer que des valeurs présentes dans les données envoyées.

## Règles non négociables

- **La forme découle des données**, jamais du goût : géographie → carte ; temps → courbe ; parties
  d'un tout → empilé ; deux variables numériques → nuage ; catégories seules → barres triées.
- **Interdits** : camembert, donut, 3D, radar, axe tronqué sur des barres, plus de neuf séries,
  carte de commune ou d'EPCI (la géométrie livrée est départements et régions).
- **Ne rien inventer** : ni valeur, ni source, ni millésime, ni note de lecture. Si le producteur
  ou la période manque, le demander.
- **Une seule valeur** → pas de figure.

## Où est le reste

La grammaire complète — table de routage mesurée sur 232 figures, nombre de séries réellement
publié, typographie française, palette, classes et rampes des cartes — est dans
`references/doctrine.md`. Le même texte est servi à l'URI `insee://doctrine/figures`. Lire la
référence avant de trancher un cas limite : catégories nombreuses, séries négatives, deux unités
sur la même figure, seuils de discrétisation d'une carte.

## Ce que renvoie un refus

Un message qui commence par un code entre crochets (`[INVALID_INPUT]`, `[INVALID_INPUT,
retryable]`, `[NOT_FOUND]`). Le lire, corriger l'argument qu'il nomme, rappeler l'outil. Ne jamais
contourner un refus en dessinant la figure à la main.

## Skills voisins

- Une colonne de codes département ou région → charger `insee-cartes` (choroplèthe ou symboles,
  classes, rampes, valeurs manquantes).
- Plusieurs figures pour un même texte → charger `insee-dossier` (plan, ordre, numérotation).
