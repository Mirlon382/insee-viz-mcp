# Insee figures — an MCP app that keeps an LLM inside Insee's visual grammar

**Seven figure forms measured from Insee's own publications, one editorial contract, zero chart junk — rendered server-side so the model cannot improvise.**

[![CI](https://github.com/Mirlon382/insee-viz-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Mirlon382/insee-viz-mcp/actions/workflows/ci.yml)
[![image](https://img.shields.io/badge/image-mirlon382%2Finsee--viz--mcp-blue)](https://hub.docker.com/r/mirlon382/insee-viz-mcp)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![The figure viewer inside an MCP Apps host](docs/app-view.png)

Ask a general-purpose LLM for "a chart" and you get a gradient donut with a
truncated axis. This server answers with the forms Insee actually publishes,
each wrapped in the same editorial block (`Lecture / Champ / Source`): it picks
the form from the shape of the data, validates the metadata, and renders
deterministic SVG. The model chooses nothing visual — it fills a typed contract.

The set of forms is not a guess. Every figure on insee.fr is a Highcharts spec served as XML at
`/fr/graphique/xml/<article>/figure<N>`, so the house grammar can be counted instead of imitated.
Harvesting **232 figures from 116 publications** gives:

| Form | Figures | Share |
|---|---|---|
| Courbe (line) | 53 | 23 % |
| Barres horizontales (14 stacked) | 48 | 21 % |
| Colonnes verticales (12 stacked) | 41 | 18 % |
| Carte choroplèthe | 40 | 17 % |
| Combo colonnes + courbe, second axis | 18 | 8 % |
| Carte en symboles proportionnels | 9 | 4 % |
| Combo colonnes + nuage | 9 | 4 % |
| Nuage de points | 7 | 3 % |
| Aires empilées | 3 | 1 % |
| Barres + nuage / radar | 4 | 2 % |

Series per figure: 4 → 43, 5 → 38, 6 → 10, 7 → 12, 8–9 → 6. **47 % of published figures carry four
series or more**, which is why this server accepts nine lines and eight grouped bars instead of the
prototype's four and three. **19 % are stacked**, and **none of the 232 is a pie chart**.

Every renderer is audited against the figure it copies — the article id, the `hc_*` parameters that
were reproduced, and what was left out: [`docs/conformity.md`](docs/conformity.md). What is done and
what is next, with estimates: [`ROADMAP.md`](ROADMAP.md).

**Unofficial.** This is not an Insee product and carries no endorsement: the figures imitate
Insee's published grammar, and the optional `meta.brand` wordmark exists only for reproducing a
figure Insee itself published.

Built on FastMCP 4 and the MCP Apps extension, laid out the way
[McpSquelette](https://github.com/Mirlon382/McpSquelette) lays out a server:
settings, logging, lifespan, error contract, middlewares, both transports, a
container image and the Kubernetes manifests are infrastructure, and `tools/`
holds only the figure logic.

## What it does

| Data shape | Figure | Tool |
|---|---|---|
| one indicator + official geographic code | choropleth, four sequential ramps, quantile classes or the publication's own thresholds | `render_map` |
| one volume + official geographic code | proportional-symbol map, area-scaled bubbles | `render_symbol_map` |
| one indicator + category | horizontal ranked bars, value printed at the bar end, 2–8 series | `render_bars` |
| parts of a whole + category | stacked or 100 % stacked bars/columns | `render_bars` (`stacking`) |
| one indicator + period | line chart, time-proportional axis, direct end labels, up to 9 series, optional second axis and log scale | `render_line` |
| components + a total in another unit | columns + line on a second axis, or stacked areas | `render_combo` |
| two numerics | scatter, optional groups and fit line | `render_scatter` |
| one row, a pie chart request | no figure: the doctrine refuses it and gives the alternative | — |

Every figure carries a title that states a result, the unit under the title, and
a footer in Insee's order: `Lecture :` (one sentence with a value), `Champ :`
(geographic field and population), `Source :` (producer + operation + vintage).
French typography is enforced by code: narrow no-break space as thousands
separator, comma decimal, no trailing zero on axis labels.

## Showcase — the three original prompts

The screenshots below are the actual output of `examples/make_demo.py`, built
from the Insee data files shipped in `examples/data/`.

### 1. A map, with the publication's own class breaks

![Choropleth of population density by département, 2022](docs/figure-carte.png)

**Prompt**

> Cartographie la densité de population par département en 2022, avec les seuils
> de l'Insee (50, 75, 150 et 300 habitants au km²).

**What happens**

1. The routing table in the `insee-figure` skill sends a geography column to a
   choropleth — and says that a map must show a rate, a density or a share,
   never a raw count.
2. The model calls
   `render_map(rows=…, level="departement", thresholds=[50, 75, 150, 300], decimals=0)`.
3. The tool answers:
   `Map ready — 96 territories, 5 classes, values from 15 to 20 054.`

**Why it looks like that**: Insee prints fixed thresholds for skewed variables
rather than quintiles, so the API accepts them; the legend labels the classes
(`Moins de 50`, `De 50 à moins de 75`, …, `300 et plus`) instead of showing bare
boundary ticks; missing territories are grey; the projection is Lambert-93, not
equirectangular.

### 2. Bars, ranked, with the average called out

![Ranked bars of access time to everyday services by type of commune](docs/figure-barres.png)

**Prompt**

> La figure Insee des temps d'accès moyens aux services de la vie courante selon
> le type de commune (BPE 2025), avec la moyenne France mise en avant.

**What happens**

`render_bars(sort="desc", highlight="Ensemble", value_suffix="min", decimals=1)`
— nine categories, the average in dark blue against light-blue peers, value at
the bar end, labels wrapped at 40 characters so nothing is truncated.

**The figure says something**: the longest bar is not a city. Residents of
dispersed non-periurban rural communes spend 8.1 minutes on average reaching the
everyday-services basket, against 2.3 minutes in large urban centres.

### 3. A line, with two series and no false axis drama

![Monthly price indices of imported raw materials, 2013-2026](docs/figure-courbe.png)

**Prompt**

> Trace l'évolution des indices de prix des matières premières importées hors
> énergie depuis 2013, en euros et en devises.

**What happens**

`render_line(series=…, decimals=0)` — a time-proportional x axis, horizontal
gridlines only, each line labelled at its right end (the right margin is computed
from the longest label, so it never runs off the canvas), a marker on the last
known point, and a hole in the data breaks the line instead of interpolating it.

## What it refuses

The doctrine is as much a filter as a renderer. From the `insee-figure` skill
(the same text at `insee://doctrine/figures`):

> Camembert, donut, 3D, ombres, dégradés décoratifs. **Zéro camembert sur 232
> figures** : des barres classées montrent les mêmes parts et se comparent
> exactement.

> Radar / polaire : 2 figures sur 232, et le format ne se lit pas sans
> apprentissage.

> Une carte de commune ou d'EPCI : la géométrie livrée est métropolitaine,
> départements et régions.

And `render_bars` refuses to draw an unreadable wall of bars — a refusal the
caller can act on, so it carries an error code:

```
[INVALID_QUERY] 20 categories: aggregate to the 12 largest plus 'Autres' before
drawing; an Insee bar figure stays readable at a glance.
```

A figure can be rendered with incomplete metadata, but never silently: missing
`unit`, `lecture` or `champ` come back as warnings in the tool result and in the
viewer, so the model is pushed to finish the editorial block.

```
Warnings: meta.unit is missing: Insee prints the unit under the title ('en %',
'en minutes', 'indice base 100 en 2010'). meta.lecture is missing: add one
factual sentence with a value, e.g. 'En 2025, les habitants ... mettent en
moyenne 8,1 minutes ...'.
```

## Tools

| Tool | Arguments | Purpose |
|---|---|---|
| `render_map` | `rows[{code,value,name?}]`, `meta`, `level`, `classes`, `method`, `thresholds`, `decimals`, `value_suffix`, `ramp`, `credit` | Choropleth (départements or régions), four ramps |
| `render_symbol_map` | same rows, `hue`, `decimals`, `value_suffix`, `credit` | Proportional-symbol map for a volume |
| `render_bars` | `rows[{label,value,series?}]`, `meta`, `orientation`, `sort`, `highlight`, `show_values`, `decimals`, `value_suffix`, `stacking` | 1 series, 2–8 grouped, or stacked (normal / 100 %) |
| `render_line` | `series[{label,points[{x,y}],axis?}]`, `meta`, `y_zero`, `y_min/y_max`, `y2_*`, `reference`, `end_labels`, `y_title`/`y2_title`, `log` | 1–9 dated series, optional second axis and log scale |
| `render_scatter` | `rows[{x,y,label?,group?}]`, `meta`, `x_title`/`y_title`, bounds, `fit`, `fit_label` | Two numerics, optional groups and fit line |
| `render_combo` | `rows[{label,value,series}]`, `series[{name,mark,axis}]`, `meta`, `stacking`, `y*`, `y2*` | Columns + line on a second axis, stacked areas, scatter overlays |

`meta` is `FigureMeta`: `title` and `source` required, `unit` strongly expected,
`lecture`/`champ` recommended, optional `number` (`Figure 2 – …`) and `brand`.

Six tools, all `READ_ONLY` — they answer from their arguments, and the same call
always yields the same figure. There is no routing tool: which form to call is
decided by the table in the `insee-figure` skill, which is where Insee's own
grammar lives, and by nothing else. Each tool declares the MCP App resource,
which is what lets a host render the viewer beside the answer.

Two resources, and three skills:

- `insee://doctrine/figures` — the full doctrine: routing table, bans, editorial
  block, typography.
- `ui://insee-viz/view.html` — the MCP App viewer (figure, data table, PNG / SVG /
  CSV links, permalink, warnings).
- `skill://insee-figure/SKILL.md` — the same doctrine as an Agent Skill
  ([SEP-2640](https://modelcontextprotocol.io/seps/2640-skills-extension), the
  `io.modelcontextprotocol/skills` extension). A host that implements it lists the
  skill with `skills/list`, loads it only when a figure is asked for, and checks
  every file against its SHA-256 manifest. `references/doctrine.md` holds the one
  copy of the guide; `insee://doctrine/figures` serves the same bytes, so a client
  without the extension loses nothing.
- `skill://insee-cartes/SKILL.md` — choropleth or symbol map, class count,
  discretisation, ramp, `null` as grey, and the maille the bundled geometry refuses.
- `skill://insee-dossier/SKILL.md` — a coherent set of 2 to 6 figures for one text:
  the plan before the first render, the reading order, numbering, and the units that
  must not move between figures. The server keeps no state: the coherence is the
  skill's job.

And a prompt, `figure_insee(donnees, objectif?)`, that wraps the whole workflow
for hosts that surface prompts.

## Install and run

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Mirlon382/insee-viz-mcp.git
cd insee-viz-mcp
uv sync
```

Build the demo figures (writes SVG + PNG + `gallery.html`):

```bash
uv run python examples/make_demo.py
```

Run the server — Streamable HTTP on `POST /mcp`, which is what this application
is:

```bash
uv run insee-viz-mcp
# endpoint: http://127.0.0.1:8000/mcp   (MCP_HOST / MCP_PORT to move it)
```

For a client that launches the process itself (Claude Desktop, an editor that
only speaks stdio), opt out of HTTP:

```bash
MCP_TRANSPORT=stdio uv run insee-viz-mcp
```

To keep it up on a Linux desktop, `deploy/systemd/insee-viz-mcp.service` binds
`127.0.0.1:8000` and restarts on failure:

```bash
cp deploy/systemd/insee-viz-mcp.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now insee-viz-mcp
```

Check what the server exposes without starting a session:

```bash
uv run fastmcp inspect insee_viz_mcp.server:mcp
```

## Downloads and permalinks

A figure is not only an SVG string in the answer. Every render writes a content-addressed directory
and returns URLs:

```
GET /f/<id>.svg | .png | .pdf | .csv | .json   immutable, cacheable for FIGURE_TTL_HOURS
GET /f/<id>                                    permalink page with Open Graph tags
GET /healthz | /metrics                        probes and Prometheus counters
```

SVG, PNG and PDF are served `inline` so a link opens the figure; append `?download=1` to get a
`Content-Disposition: attachment` save instead (the viewer's buttons do). CSV and JSON are always
attachments.

`<id>` is the first 12 hex characters of the SHA-1 of the SVG, so the same figure always lands on the
same URL, a second call costs nothing, and a link keeps working after a restart. What lands there:

- `figure.svg` — the vector original, fonts as a stack;
- `figure.png` — 1840 px twin, when `rsvg-convert` is installed;
- `figure.pdf` — printable twin from the same rasteriser;
- `data.csv` — the table behind the figure, behind a `;` separator for a French spreadsheet;
- `figure.json` — title, unit, editorial block and table, machine-readable.

Set `PUBLIC_BASE_URL` to the public origin when a proxy rewrites the scheme or host; leave it empty
and the URLs are built from the request the tool call arrived on, which is what a client connecting
by URL needs. On stdio there is no origin at all, so `urls` is empty and the caller uses `files`.
`FIGURE_TTL_HOURS` (72 by default) sweeps the directory and sets the `max-age` of the files; `0`
keeps everything and allows a year.

A client that does not render an MCP App — ChatGPT in a text-only context, an editor without the
extension — also receives an `ImageContent` PNG block, so it still shows the figure. A client that
does render the app already has the SVG and does not get a second image. Above
`INSEE_VIZ_MAX_INLINE_PNG` bytes (600 kB default) the URL is returned instead.

### Register in Hermes

With the server running (the unit above, or `uv run insee-viz-mcp`), register the
URL:

```bash
hermes mcp add insee-viz --url http://127.0.0.1:8000/mcp
```

Then `/reload-mcp now` in an open session, or start a new one. The tools appear
as `mcp_insee_viz_*`.

### Register in another MCP client

A client that speaks Streamable HTTP takes the URL, and needs the server running:

```json
{
  "mcpServers": {
    "insee-viz": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

A client that can only launch a process gets the stdio form — the transport is the
only difference, the tools are the same:

```json
{
  "mcpServers": {
    "insee-viz": {
      "command": "/absolute/path/to/insee-viz-mcp/.venv/bin/insee-viz-mcp",
      "args": [],
      "env": { "MCP_TRANSPORT": "stdio" }
    }
  }
}
```

## Container

The image serves Streamable HTTP on port 8000, runs as the non-root user `app`
(uid 1000), writes rendered figures to `/data` — a declared volume, so you can
bind or mount it — and carries `rsvg-convert`, so each figure gets its PNG and
PDF twins. `/healthz` is the probe endpoint; the Dockerfile healthcheck uses it.

**podman (rootless)**

```bash
podman build --format docker -t insee-viz-mcp .
podman run --rm -p 8000:8000 -e ALLOWED_HOSTS='["localhost"]' insee-viz-mcp
```

`--format docker` matters: podman's default OCI format **drops `HEALTHCHECK`**
and warns, so the container would run with no health status at all. With the
docker format the probe survives:
`podman inspect --format '{{.State.Health.Status}}' <container>` answers
`starting`, then `healthy` about twenty seconds in.

**docker**

```bash
docker build -t insee-viz-mcp .
docker run --rm -p 8000:8000 -e ALLOWED_HOSTS='["localhost"]' insee-viz-mcp
```

Verify it without a client — the endpoint is reachable and the tool set is
published:

```bash
curl -s -X POST http://localhost:8000/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}'
```

The image builds with `uv sync --locked`, so `uv.lock` must be current (`uv lock`
after changing dependencies). Its healthcheck hits `/healthz` rather than the MCP
endpoint: the latter answers `400` without a session
handshake, so an HTTP probe would fail on a healthy server.

**Kubernetes**

`k8s/manifest.yaml` carries the ConfigMap, the PVC, the Deployment (one replica, `strategy: Recreate`),
the Service and the Ingress, and [`docs/deploy.md`](docs/deploy.md) is the runbook: apply, verify,
what the deployment guarantees, sizing, and a troubleshooting table.

```bash
kubectl apply -f k8s/manifest.yaml
```

Three values must agree or the failure is confusing:

- `ALLOWED_HOSTS` must contain the hostname the Ingress routes, or host-origin protection returns
  `421` to every request;
- `PUBLIC_BASE_URL` should be that same public origin when the proxy rewrites scheme or host; left
  empty, the links are built from the request's own origin;
- `TRUSTED_PROXY_HOSTS` must include the Ingress controller (the manifest uses `["*"]`, safe only
  because the pod is reachable exclusively through the Ingress). Without it, uvicorn sees every
  request as coming from the Ingress and rate-limits all your users as one caller.

`/data` is a ReadWriteOnce PVC: the figures are content-addressed, so a permalink survives a restart,
and `FIGURE_TTL_HOURS` sweeps what nobody asked for. Scaling out means moving that volume to shared
storage first — the URLs would not change.

## How it works

```
LLM ──reads the skill──▶ form + contract
 │                             │
 └──render_map / bars / line───┘
            │
            ▼
   pydantic validation ──▶ deterministic SVG renderer ──▶ SVG + PNG files
                                       │
                                       └──▶ structuredContent ──▶ MCP App viewer
```

The ordering matters: the form is read from the table before anything is drawn,
so a chart type cannot be picked by taste; and rendering is pure Python, so the
same input always produces the same bytes. The SVG is placed in `structuredContent` **only when
the client declared the MCP Apps extension** — a 180 KB map never lands in a
text-only model's context; that client still gets the file paths and the summary.

The request passes through the same four middlewares as every McpSquelette
server, in this order:

```
client → Host/Origin check → ErrorHandling → RateLimit → Timing → Logging → your tool
```

`ErrorHandling` comes first so it sees the whole chain: an `AppToolError` message
reaches the caller verbatim, code included, while any other exception is replaced
by a generic message and logged in full server-side. `RateLimit` is keyed on the
caller's address, believing `X-Forwarded-For` only from `TRUSTED_PROXY_HOSTS`.

The renderers share one style module (canvas size, palette sampled from Insee
publications, gridlines, typography) and one layout toolkit (header, wrapped
notes, escaping). Adding a figure form means adding a renderer, not a prompt.

## Data shipped with the demo

| File | Source |
|---|---|
| `examples/data/densite_departements_2022.json` | [Insee, recensement de la population 2022](https://www.insee.fr/fr/statistiques/8612514), densité par département, with the publication's class breaks |
| `examples/data/temps_acces_services.json` | [Insee Première n° 2136](https://www.insee.fr/fr/statistiques/9129562), figure 1 (BPE 2025) |
| `examples/data/matieres_premieres.json` | [Insee, Informations rapides n° 285](https://www.insee.fr/fr/statistiques/9148431), octobre 2026, monthly series 2013-2026 |

Contours: [france-geojson](https://github.com/gregoiredavid/france-geojson)
(simplified départements/régions, derived from IGN ADMIN-EXPRESS, licence
ouverte).

## Tests

```bash
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

31 tests, all green before this README was written. They assert:

- the editorial contract: a figure without a `source` fails validation, a title
  never ends with a period, French number formatting (`1 813 800`, `45,8`);
- the rendered SVG: one bar per category, breaks in a series produce a second
  path, every département is drawn, legend ranges are human-readable, thresholds
  must match the class count;
- the MCP surface through a real client (`fastmcp.Client`, not a direct call):
  the six renderers are registered and annotated read-only, no `Depends` parameter
  leaks into an input schema, the viewer and the doctrine are readable, the
  prompt is listed, the SVG is withheld from a client without the extension,
  missing metadata is reported as warnings, >14 categories answers
  `[INVALID_QUERY]` with the aggregation advice, and an empty `rows` answers
  `[INVALID_INPUT]` naming the field;
- the publisher: content-addressed directories, the same SVG landing on the same id, CSV and
  JSON twins, the public URLs, the TTL sweep, a failing rasteriser that keeps the SVG instead of
  losing the figure, and an unwritable output directory reported as `[INTERNAL_ERROR]`;
- the HTTP surface: each export with its media type, immutable caching, the permalink's Open Graph
  tags, 404s for an unknown id or extension, `/healthz` and `/metrics`;
- the deployment guards: a saturated render budget answering a retryable error, the bearer gate
  accepting exactly one token, and the Prometheus text;
- both transports: `http` is the default and answers an `initialize` through the
  ASGI app, `MCP_TRANSPORT=stdio` answers the same handshake on a subprocess's
  pipes;
- the handshake names the skill and the doctrine resource and says there is no routing
  tool, the prompt points at the same table, and the doctrine names every renderer.

CI runs the same gates on Python 3.12 and 3.13, then builds the image, waits for
its healthcheck and draws a figure inside the container.

## Layout

```
.env.example                  # every variable, documented — copy to .env
LICENSE                       # MIT
SECURITY.md                   # what this server does and does not protect
.dockerignore                 # keeps the build context to what the image needs
.github/workflows/ci.yml      # ruff + pytest on 3.12/3.13, then the image healthcheck
.pre-commit-config.yaml       # ruff on every commit
Dockerfile                    # multi-stage, non-root, /data volume, healthcheck
k8s/manifest.yaml             # ConfigMap + PVC + Deployment + Service + Ingress
pyproject.toml                # deps, console script, ruff + pytest config
deploy/systemd/               # user unit for a long-running HTTP server on Linux
src/insee_viz_mcp/
  server.py                   # entrypoint: settings, lifespan, middlewares, transports
  settings.py                 # every configurable value
  logging.py                  # log format and level
  lifespan.py                 # the publisher and the contour cache, opened once
  errors/                     # AppToolError + ErrorCode
  models/                     # figures.py (the contract), results.py
  tools/
    __init__.py               # the single registration point
    figures/{map,symbol_map,bars,line,scatter,combo}.py  # one form per module
    figures/common.py         # warnings, refusals, the ToolResult shape
  resources/                  # doctrine + app viewer + their URIs
  skills.py                   # publishes the Agent Skills (SEP-2640)
  prompts/figure.py           # the prepared workflow
  utils/                      # publish.py (files + rasteriser), apps.py, client_host.py
  routes.py                   # /f/<id>, /healthz, /metrics
  middleware.py               # render budget, optional bearer gate
  metrics.py                  # Prometheus counters
  charts/{bars,line,choropleth,scatter,combo,symbol_map}.py   # the renderers
  style.py                    # palette, typography, French number formatting
  svgkit.py                   # SVG primitives, header, notes block
  geo.py                      # Lambert-93 projection, bundled contours
  data/{view.html,*.geojson}
  data/skills/{insee-figure,insee-cartes,insee-dossier}/
examples/make_demo.py         # the demo figures
ROADMAP.md                    # what is done, what is next, and the estimates
tests/                        # speak the real protocol; conftest points the output at tmp_path
docs/                         # screenshots, deploy.md
```

Adding a tool follows the skeleton's rule: models in `models/`, the function in
`tools/<name>/tools.py`, the test in `tests/`, and one line in
`tools/__init__.py`. Registration lives only there — an unregistered tool is the
only "disabled" the protocol guarantees.

## Licence and attribution

The code is **MIT** — see [LICENSE](LICENSE).

It ships third-party material, and a public copy has to say so:

| What | Source | Licence |
|---|---|---|
| `departements.geojson`, `regions.geojson` | [france-geojson](https://github.com/gregoiredavid/france-geojson), derived from IGN ADMIN-EXPRESS (simplified shapes) | Licence Ouverte 2.0 (Etalab) — attribution required |
| `examples/data/*.json` and the numbers in `docs/*.png` | Insee — each file names its publication | Licence Ouverte 2.0 — attribution required |
| `docs/app-view.png`, the figure screenshots | output of this server, over the data above | as the data above |

Every rendered figure carries its `Source :` line by design, which is what the Insee licence asks of
a reuse. No Insee or IGN logo is bundled, and nothing here implies endorsement: see the disclaimer at
the top.

## Limits (still deliberate)

- **Metropolitan France only** for maps: no overseas inset, no commune or EPCI geometry. A zoom on a
  region needs a département→region lookup that is not bundled, so it is not offered rather than
  approximated.
- **Nine series is a ceiling**, not a rule. Past that the legend wraps into the plot area.
- **No pie, no radar, no 3D.** Zero pies and two radars in 232 published figures; the doctrine
  refuses them by name.
- **The viewer loads the MCP Apps SDK from unpkg** (declared in the resource CSP). Vendoring it is a
  supply-chain decision with its own update path. A host without the extension gets the inlined PNG,
  the permalink and a text summary.
- **One replica.** The figure volume is ReadWriteOnce; scale-out needs an object store or an RWX
  volume first (`docs/deploy.md`).
- **No authentication by default.** The server is read-only and meant to be public; set `AUTH_TOKEN`
  for a bearer gate, or terminate OAuth 2.1 in front. The host check, the rate limiter and the render
  budget are the only other guards.

- Metropolitan France only for maps: no overseas insets, no commune-level
  geometry.
- No scatter plot, no stacked bars; at most 3 grouped series and 4 lines.
- The viewer loads the MCP Apps SDK from unpkg (declared in the resource CSP).
  A host without the extension gets file paths and a text summary, not the
  iframe.
- Files are written to `~/.cache/insee-viz/` inside the container to `/data`;
  `INSEE_VIZ_OUT` changes it, and there is no cleanup policy yet.
- No authentication: the host/origin check and the rate limiter are the only
  guards. Put it behind a gateway before exposing it.
