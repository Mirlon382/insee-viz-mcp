# Roadmap — from three prototype forms to Insee's real figure grammar

Living document. It is amended at the end of every pull request: the status column,
the estimate/actual column, and the change log at the bottom. If this file and the
code disagree, this file is stale and gets fixed in the same PR.

Owner: `mirlon-agent` · Target: `0.3.0` → `1.0.0` · Started 2026-11-28.

## 1. Why — the measurement the plan rests on

Every figure on insee.fr is a Highcharts spec served as XML at
`https://www.insee.fr/fr/graphique/xml/<article>/figure<N>`. Harvested **232 figures from
116 publications** (sitemap-derived, IDs sorted descending = current practice); every
figure below is a counted figure, not an impression. Raw harvest in
`/workspace/research` on the build box; the aggregate is reproducible with the snippet in
`insee-visual-standards` → `references/insee-chart-grammar.md`.

| Form | Figures | Share |
|---|---|---|
| Courbe (line) | 53 | 23 % |
| Barres horizontales (14 empilées) | 48 | 21 % |
| Colonnes verticales (12 empilées) | 41 | 18 % |
| Carte choroplèthe | 40 | 17 % |
| Combo colonnes + courbe, double axe | 18 | 8 % |
| Carte en symboles proportionnels | 9 | 4 % |
| Combo colonnes + nuage | 9 | 4 % |
| Nuage de points | 7 | 3 % |
| Aires empilées | 3 | 1 % |
| Barres + nuage | 2 | 1 % |
| Radar / polaire | 2 | 1 % |

Series per figure: 4 → 43, 5 → 38, 6 → 10, 7 → 12, 8–9 → 6. **109 of 232 (47 %) carry four
series or more; 66 (28 %) five or more.** Stacked figures: 43 (19 %). Pie charts: **0**.

Consequences, and the whole reason for this roadmap:

- the `max_length` of 4 series (line) and 3 series (bar) in `models/figures.py` is a
  prototype artefact that fails the first real request;
- stacking is absent, not mis-parameterised — 19 % of Insee output is stacked;
- scatter is refused by `recommend_chart` while Insee publishes it in 7 % of figures and as
  an overlay in 5 % more;
- maps are one hue and one level, while Insee runs four sequential ramps, symbol maps,
  region zooms and an overseas inset;
- a figure cannot be downloaded by the client that asked for it, which a public
  ChatGPT-facing server must fix.

## 2. Decisions taken (do not reopen without a reason)

1. **Hosting**: Kubernetes, behind an Ingress, on a public HTTPS hostname. **One replica for
   now** (decided 2026-11-28): `/data` can be an RWO PVC, so no object store and no shared
   filesystem is required. Files stay content-addressed anyway, because a restart, a pod
   reschedule or a scale-out must not break a link already pasted in a chat. GC stays
   mandatory — a single volume with no sweeper fills up.
2. **Palette**: switch to Insee's *web* palette — `#174695`, `#FB5A5A`, `#268DFF`, `#BF8101`,
   `#949494`, `#26A44B`. The print ramp (`#194E9B`, `#57A9FC`) survives only as a `theme`
   option, not as the default.
3. **Process**: one GitHub issue per item below, one PR per issue, merged in the numbered
   order. No PR touches a later item's scope.
4. **Imitation, not endorsement**: no Insee logo, `meta.brand` stays opt-in, maps carry
   `©IGN-Insee` only when the data is Insee's, and every figure keeps its `Source :` line.
5. **No pie, no 3D, no radar.** Radar is 2 figures out of 232 and costs a whole polar
   engine; it stays out until someone asks with a use case.
6. **No routing tool** (2026-12-01). `recommend_chart` was removed rather than fixed. On a
   25-case corpus of realistic column profiles it scored 16/25, and the nine misses came from
   four structural defects: the combo branch sat behind the line branch and was unreachable for
   any dated dataset, no notion of rate vs volume (so a map of jobs was called a choropleth while
   the same paragraph said "never a raw count"), the region level was guessed from the column
   name, and `text` columns were dropped with a refusal claiming there was no measure. The table
   itself was right all along: it is now read from the `insee-figure` skill, and the handshake
   says so.

## 3. Work items, in merge order

Estimates are *agent working time* per item (implement + tests + CI green + PR body), not
calendar time waiting for review. Range rather than point estimate.

| # | Issue | Branch | Scope | Done when | Est. | Actual | Status |
|---|---|---|---|---|---|---|---|
| 1 | Style core + web palette | `feat/style-core` | `style.py`/`svgkit.py` rebuilt around the measured grammar: web palette, 4 sequential ramps, wrapped top-centre legend, axis titles at axis ends, zero-line, annotation with leader, `<desc>`, `theme` switch | golden SVGs for the 3 existing forms; palette asserted in tests; no visual regression on the 3 demo figures | 1 h 15 | 1 h 20 | **done** (#10) |
| 2 | Series capacity | `feat/series-capacity` | line 4 → 9 series, bars 3 → 8, 9-colour ramp + neutral, legend wrapping, collision-free end labels, negative values, per-series `axis: left\|right`, optional log axis | a 6-line figure and a 6-series grouped bar figure render legibly; legend never overflows the canvas | 2 h | 1 h 55 | **done** |
| 3 | Stacked & 100 % stacked | `feat/stacked` | `stacking: none\|normal\|percent` on bars/columns, segment labels when the segment fits, totals, negative-segment handling, routing rule "stacked only for parts of a whole" | 19 %-of-corpus case reproduced; 100 % stack sums to 100 within rounding | 1 h 30 | 1 h 05 | **done** |
| 4 | Scatter | `render_scatter` | two numerics → nuage, point size/opacity, optional fit line, outlier labels, `recommend_chart` stops refusing it | routing test: two numeric columns → scatter, not "hors périmètre" | 1 h | 1 h 00 | **done** |
| 5 | Combo + area | `feat/combo-area` | columns + line on a secondary axis (Insee's contributions figure), columns + scatter overlay, area and stacked area | the 18-figure combo form reproduced from its own XML parameters; both axes titled and scaled independently | 2 h | 2 h 20 | **done** |
| 6 | Download & permalink | `feat/downloads` | content-addressed output `<id>.{svg,png,pdf,csv}`, `GET /f/<id>.<ext>` + HTML permalink with Open Graph tags, viewer buttons, `ImageContent` PNG for text-only clients, `PUBLIC_BASE_URL`, TTL + GC | a client with no MCP Apps support still receives a visible image and a working link; `curl /f/<id>.png` returns 200 after a pod restart | 2 h 30 | 2 h 35 | **done** |
| 7 | Maps, second pass | `feat/maps-2` | proportional-symbol map, four sequential ramps, explicit thresholds, Insee class wording, region zoom, overseas inset, `©IGN-Insee` credit, 4–6 classes | a 5-class red-ramp map and a symbol map match the harvested parameters; no-data grey and legend labels asserted | 2 h 30 | 2 h 10 | **done** (zoom + overseas inset deferred) |
| 8 | Public hosting hardening | `feat/k8s-hardening` | Ingress hostname, `ALLOWED_HOSTS`/`TRUSTED_PROXY_HOSTS`/`PUBLIC_BASE_URL`, RWO PVC for `/data`, single-replica deployment with a render semaphore, quotas and 429, `/healthz`, metrics, bearer/OAuth for non-anonymous use, self-hosted ext-apps SDK in the viewer | manifests apply on the cluster; `/f/<id>` survives a pod restart; a load test at the rate limit answers a JSON-RPC rate-limit error after handshake requests are excluded from the budget | 1 h 15 | 1 h 30 | **done** (ext-apps SDK still from unpkg) |
| 9 | Doctrine, docs, audit | `docs/doctrine-v2` | routing table rewritten for 7 forms, refusals with the census behind them, README with the table above and a regenerated gallery, SECURITY + deployment guide, final conformity audit of every rendered form against its XML reference | every form has a reference XML and a golden SVG; README screenshots regenerated from the final code | 1 h 30 | 1 h 10 | **done** |

**Total: ≈ 15 h 30 of working time** (range 12 h 30 – 19 h 30), delivered as nine PRs.

## 4. Check-in protocol

- Each item ends with: PR opened, CI green, ROADMAP status flipped to `done` with the actual
  time, and a one-paragraph note in the PR body saying which XML it was validated against.
- Expected pace from a cold start: items 1–2 by ≈ 3 h 15, items 3–5 by ≈ 7 h 45, items 6–7 by
  ≈ 12 h 45, items 8–9 by ≈ 15 h 30. If a message asks for status mid-flight, the answer is this
  table plus whatever is uncommitted in the working tree.
- An estimate that overruns by more than 50 % is not quietly absorbed: it is written into the
  change log with the reason.

## 5. Non-goals (for this cycle)

- Commune-level geometry (ADMIN-EXPRESS at that level is ~50 MB; a separate decision).
- Pie charts, 3D, radar, treemap, waterfall, boxplot (0 occurrences in the corpus except the
  two polar figures).
- Interactive client-side charting: the server keeps rendering deterministic SVG, the viewer
  stays a viewer. Highcharts is not a dependency.
- An account system. Public read-only renders stay anonymous behind quotas; anything
  stateful gets a bearer token or OAuth 2.1 resource-server metadata.

## 6. Risks

| Risk | Mitigation |
|---|---|
| Marianne (Insee's typeface) is not redistributable | keep the fallback stack; do not bundle the font; document it; test with DejaVu |
| PNG/PDF rasterisation is CPU-bound and slow (~150 ms/figure) | semaphore + per-request budget; cache by content hash, never rasterise twice |
| A pod restart or reschedule loses `/data`, breaking links already shared | RWO PVC + content-addressed names; a link outlives the pod (item 8) |
| The viewer loads the MCP Apps SDK from unpkg (CSP) | vendor the SDK into the resource in item 8 |
| ChatGPT custom connectors are gated to Business/Enterprise/Edu on web | document it; keep ImageContent fallback so ordinary clients still see figures |
| Golden-SVG tests are brittle | assert structure and invariants (counts, bounds, labels), not byte equality, except for one canonical figure per form |

## 7. Open actions (not code)

These need a credential, a cluster or a decision, so they are recorded here rather than silently
missing:

1. **Publish the 0.3.0 image.** Docker Hub has `latest` and `0.2.0`; the manifest names `0.3.0`.
   Push the tag `v0.3.0` (the `Release` workflow builds and pushes on tag) or build and push by hand.
   See `docs/deploy.md` §0.
2. **Apply `k8s/manifest.yaml`** with your hostname in three places, and create the TLS secret.
3. **Vendor the MCP Apps SDK** instead of loading it from unpkg (supply chain, item 8 deferral).
4. **Region zoom and the overseas inset** for maps (item 7 deferral): needs a département→region
   lookup and DOM contours.
5. **Wire `svgkit.annotation()`** to a tool parameter — the primitive exists, `hc_annotation` is the
   last editorial element of the Insee grammar not exposed.

## 8. Change log

- **2026-12-01 (c)** — 0.5.0: **`recommend_chart` removed**. The benchmark (25 realistic column
  profiles, 3 ambiguous cases excluded) put it at 16/25, with four structural defects behind the
  nine misses; a classifier that contradicts its own paragraph costs more than it adds. The routing
  table it was transcribing lives in the `insee-figure` skill, so the tool added a failure mode
  without adding information. The handshake now says there is no routing tool, names the skill
  (`skill://insee-figure/SKILL.md`) and the doctrine resource that serves the same bytes, and the
  prompt points at the same table. `ColumnProfile` and `models/routing.py` went with it; the tool
  surface is the six renderers, asserted by equality in the tests.
- **2026-12-01 (b)** — 0.4.0: two more skills, `skill://insee-cartes/SKILL.md` and
  `skill://insee-dossier/SKILL.md`. The first splits the two map forms and fixes what makes a map
  readable (classes 4–6, publication thresholds when they exist, one vintage, `null` as grey, ramp
  kept across a set, metropolitan-only geometry). The second describes the only multi-figure
  workflow the server cannot encode in a schema: plan before render, reading order, `meta.number`,
  units and `champ` held constant — and states that the server keeps no state between calls, so
  the coherence is the model's. The tests now loop over the three skills, so a fourth inherits
  every invariant (manifest, digests, name/URI agreement, no dead reference, no unregistered tool).
- **2026-12-01** — 0.3.1: the doctrine is also an Agent Skill, `skill://insee-figure/SKILL.md`
  (SEP-2640, `io.modelcontextprotocol/skills`). One copy on disk
  (`data/skills/insee-figure/references/doctrine.md`), two addresses — the skill file and
  `insee://doctrine/figures` — asserted equal by a test. Eight tests in `tests/test_skills.py`
  cover capability declaration, manifest digests and sizes, `skills/get` by URI with `-32602` on
  an unknown one, and dead relative references. No dependency change: FastMCP 4.2.5 already ships
  the extension. `INSTRUCTIONS` and the tool descriptions are untouched, so a client without the
  extension sees exactly what it saw in 0.3.0.
- **2026-11-28** — v1 created after the census and the three decisions (k8s hosting, web
  palette, issue-then-PR order). No items started.
- **2026-11-28 (k)** — wrap-up PR: tag-triggered `Release` workflow (image publish was the dangling
  step behind the 0.3.0 manifest reference), SECURITY.md refreshed for the served files, `/metrics`
  and the optional token, deploy guide gained a §0 on publishing the image. Open actions recorded.
- **2026-11-28 (j)** — item 9 merged: doctrine rewritten for seven forms with the census as its
  argument, `recommend_chart` text updated, README rebuilt around the census, `docs/conformity.md`
  audit (reference figure + copied parameters + gaps per form), demo gallery regenerated.
  **All nine items closed.** Total 14 h 55 against a 15 h 30 estimate.
- **2026-11-28 (i)** — item 8 merged: ConfigMap/PVC/Deployment(Recreate)/Service/Ingress, `/healthz`
  probes, `/metrics`, a render budget and an optional bearer gate, docs/deploy.md, version 0.3.0.
  The ext-apps SDK is still loaded from unpkg: vendoring it is a supply-chain decision for later.
- **2026-11-28 (h)** — item 7 merged: `ramp` (4 hues), Insee's lowercase class wording, `©IGN-Insee`
  credit, `render_symbol_map` with area-proportional bubbles. Region zoom and the overseas inset are
  out: they need EPCI/commune or DOM geometry, tracked as a separate decision.
- **2026-11-28 (g)** — item 6 merged: content-addressed `<id>/` directories (svg/png/pdf/csv/json),
  `/f/<id>[.ext]`, permalink page with Open Graph tags, `/healthz`, inlined PNG block, viewer buttons
  pointing at URLs, TTL sweep at startup and every 25 publishes. On estimate.
- **2026-11-28 (f)** — item 5 merged: `render_combo` (columns + line, columns + scatter, stacked area),
  two bugs found on the render (line series flattened by the stack domain; areas excluded from the
  stack) and fixed. Slightly over estimate (2 h 20 vs 2 h).
- **2026-11-28 (e)** — item 4 merged: `render_scatter` + router change; two label-collision bugs found
  on the render (label/label, then label/dot) and fixed before the PR. On estimate.
- **2026-11-28 (d)** — item 3 merged: `stacking: none|normal|percent` on both orientations, negative
  segments on the far side of zero, inside labels only where the segment fits, routing hint for
  « part de / structure / composition ». Under estimate.
- **2026-11-28 (c)** — item 1 merged (#10): web palette, Theme, ramps, legend/annotation, measured
  wrap (also fixed a real clipping bug in the notes block). Item 2 merged: line cap 9, bar cap 8,
  per-series second axis, log axis, axis titles. Both on estimate.
- **2026-11-28 (b)** — single replica confirmed: item 8 down from 2 h to 1 h 15 (no RWX
  volume, no object store, no cross-pod cache), total 16 h → 15 h 30. Merge policy recorded:
  the `save-main` ruleset requires 0 approving reviews and blocks direct pushes, so PRs are
  squash-merged by the agent once CI is green.
