# Security policy

## Reporting a vulnerability

Open a [private security advisory](https://github.com/Mirlon382/insee-viz-mcp/security/advisories/new)
rather than a public issue. Expect an answer within a week.

## What this server does and does not protect

Being explicit is more useful than a badge.

- **No authentication by default.** An HTTP deployment serves whoever can reach the port. Set
  `AUTH_TOKEN` to require `Authorization: Bearer <token>` on every MCP request (constant-time
  comparison), or terminate OAuth 2.1 in front — the built-in gate is a lock, not an identity
  provider. The systemd unit binds loopback for that reason, and `stdio` has no network surface.
- **`ALLOWED_HOSTS` defaults to `["*"]`** and logs a warning at startup: it accepts any `Host`
  header. Set the real hostname before publishing, or host-origin protection is decoration.
- **Rate limiting is per process and in memory**, and a restart resets the counters. It counts calls;
  `MAX_CONCURRENT_RENDERS` bounds how many renders are in flight, which is the limit that protects one
  CPU. Both are per replica.
- **`mask_error_details=True` is deliberate.** Only `AppToolError` text is public, so never put a
  token, an internal URL or a stack trace in a tool's error message — including the new
  output-directory failure, which quotes the path on purpose.
- **The rendered files ARE served, on purpose.** `/f/<id>.{svg,png,pdf,csv,json}` and `/f/<id>` are
  public, immutable and cacheable for a year; the id is the first 12 hex characters of the SVG's
  SHA-1 and is validated against that shape before the filesystem is touched, so a path traversal is
  not expressible. Anyone with a link can read a figure — that is the feature. What the files contain
  is the figure, its editorial block and the table behind it, never a caller's data beyond that.
  `FIGURE_TTL_HOURS` (72 by default) eventually removes what nobody asked for.
- **`/metrics` is unauthenticated** even when `AUTH_TOKEN` is set: it exposes counters only — tool
  names, counts, cumulative durations, refusal reasons — never arguments or data. Scrape it from
  inside the cluster, or block the path at the Ingress.
- **The MCP App viewer runs untrusted data.** `structuredContent` came from a model's call and
  crosses into the iframe's DOM; the viewer must keep treating it as text. It loads the MCP Apps SDK
  from unpkg, declared in the resource CSP — pin or vendor it if that origin worries you. That
  dependency is the largest supply-chain surface in the project and is tracked as an open action in
  `ROADMAP.md`.

## Scope

Vulnerabilities in this repository's own code — the middleware chain, host/origin protection, the
error contract, the SVG renderers, the viewer, the container image and the Kubernetes manifest — are
in scope. A weakness in a client that consumes the server, or in an Insee/IGN data source, is not.
