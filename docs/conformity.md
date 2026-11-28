# Conformity audit — every form against the Insee figure it copies

Each renderer was built from a real figure, not from a style guide. The reference is the Highcharts
spec that insee.fr serves for that figure (`https://www.insee.fr/fr/graphique/xml/<article>/figure<N>`),
and the columns below say what was copied and what was deliberately left out.

| Form | Renderer | Reference | Copied | Not copied |
|---|---|---|---|---|
| Courbe | `charts/line.py` | [8983204 / figure1](https://www.insee.fr/fr/statistiques/8983204) — 3 series, `hc_axis_titles = ;(indice base 100 en 2019)` | horizontal gridlines only, ticks of length 0, unit at the axis end, time-proportional x axis, end labels pushed apart | the interactive zoom; a series beyond nine |
| Barres | `charts/bars.py` | [8987281 / figure4](https://www.insee.fr/fr/statistiques/8987281) — `hc_colors = #042F80;#145CBF;#248BFF` | ranked horizontal bars, value at the bar end, highlight in the dark tone, top-centre legend | the histogram radius (Insee sets `0`; ours is 0 too, so nothing to copy) |
| Colonnes empilées | `charts/bars.py` (`stacking`) | [8354581 / figure2](https://www.insee.fr/fr/statistiques/8354581) — 7 series, `hc_series_stacked = true` | stacking from the zero line, negatives on the far side, legend wrapping to three rows | 100 % stacks with a mixed-sign total: Insee does not publish one in the corpus, ours refuses nothing but documents the assumption |
| Aires empilées | `charts/combo.py` (`mark="area"`) | [9002447 / figure3](https://www.insee.fr/fr/statistiques/9002447) — 5 area series, `hc_series_stacked` | bands from zero to the top of the stack, edges extended to the plot | the smoothing Highcharts applies to some area charts, which changes the data |
| Colonnes + courbe | `charts/combo.py` | [8996855 / figure2](https://www.insee.fr/fr/statistiques/8996855) — `hc_series_types = column;column;column;column;line`, `hc_axis_titles = ;évolution en %;contributions en points` | four stacked columns, one line on the right-hand axis, both axis titles at the axis ends, gridlines from the left axis only | the second gridline set Insee leaves off — we match it |
| Nuage | `charts/scatter.py` | [8994289 / figure3](https://www.insee.fr/fr/statistiques/8994289) — `hc_series_types = scatter;scatter;scatter;scatter` | one dot per observation, groups by colour, labels that avoid collisions, horizontal gridlines only | Highcharts' jitter and tooltips; the fit line is off unless asked for, as in the reference |
| Carte choroplèthe | `charts/choropleth.py` | [8995603 / figure3](https://www.insee.fr/fr/statistiques/8995603) — 5 classes, `hc_colors = #FFB9BB;…#520408`, `hc_bornes`, `hc_classes_libelles`, `hc_credits_text = ©IGN-Insee 2026` | four ramps, 4–6 classes, explicit thresholds, labels `moins de X` / `de X à moins de Y` / `Y ou plus`, white borders, grey no-data, credit line | the region zoom (`hc_zoom_zone`), the overseas inset, the `hc_annotation` callout |
| Carte en symboles | `charts/symbol_map.py` | [8995663 / figure3](https://www.insee.fr/fr/statistiques/8995663) — `hc_type = mapbubble` | grey outlines, area-proportional bubbles, three size references, credit | the bubble clustering Insee applies when territories overlap; ours draws them in ascending order so the largest stays on top |

## Known gaps, in order of how likely they are to matter

1. **Region zoom and overseas inset** on maps. Needs a département→region lookup and DOM contours.
2. **Annotations** (`hc_annotation`, `hc_annotation_pos`) — a printed callout with a leader. The
   primitive exists (`svgkit.annotation`) and is not yet wired to a tool parameter.
3. **The figure/table toggle** exists in the viewer as "Données"; Insee's version also prints the
   table as a printable figure. Ours exports CSV/JSON instead.
4. **Radar** — two figures in 232, deliberately absent.

## How this was measured

```python
# 232 figures, 116 publications
ids = sorted({int(m) for m in re.findall(r"/fr/statistiques/(\d{6,})", sitemap_xml)}, reverse=True)
for aid in ids[:1000]:
    html = get(f"https://www.insee.fr/fr/statistiques/{aid}")
    for fig in set(re.findall(r'data-graphique="/fr/graphique/xml/' + str(aid) + r'/(figure\d+)"', html)):
        spec = get(f"https://www.insee.fr/fr/graphique/xml/{aid}/{fig}")
```

Counts per form, series per figure and stacked share come from `hc_type`, `hc_series_types`,
`hc_series_stacked` and the number of `hc_colors` entries. The harvested XML is not committed: it is
Insee's, and each figure's `Source :` line is what the licence asks for.
