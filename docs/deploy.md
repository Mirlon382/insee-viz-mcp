# Deploying on Kubernetes

What this guide assumes: one replica, an nginx Ingress, an HTTPS hostname, and a
ReadWriteOnce volume for the rendered figures. `k8s/manifest.yaml` holds all of it.

## 0. Publish the image first

CI builds the image on every push but never pushes it, so the tag in the manifest does not exist
until a release ran:

```bash
git tag v0.3.0 && git push origin v0.3.0     # needs DOCKERHUB_USERNAME / DOCKERHUB_TOKEN secrets
```

Without the secrets, push it by hand:

```bash
docker buildx build --platform linux/amd64 \
  -t mirlon382/insee-viz-mcp:0.3.0 -t mirlon382/insee-viz-mcp:latest --push .
```

Check before applying — a manifest that names a missing tag fails as `ImagePullBackOff`, which looks
like a cluster problem and is not:

```bash
docker manifest inspect mirlon382/insee-viz-mcp:0.3.0 >/dev/null && echo tag ok
```

## 1. Before you apply

Three values must agree, and a mismatch is not obvious from the error:

| Where | What |
|---|---|
| Ingress `spec.rules[].host` and `spec.tls[].hosts` | the public hostname |
| ConfigMap `ALLOWED_HOSTS` | `["<that hostname>"]`, or host-origin protection answers 421 to everything |
| ConfigMap `PUBLIC_BASE_URL` | `https://<that hostname>`; leave it empty only when the proxy preserves scheme and host, since links otherwise fall back to the request origin |

Then set `namespace:` on each object (it is commented in the file), and pin the image:

```bash
kubectl apply -f k8s/manifest.yaml
kubectl -n mcp rollout status deploy/insee-viz
kubectl -n mcp get pods -l app=insee-viz
```

## 2. Verify without a client

```bash
host=insee.example.com
curl -s https://$host/healthz            # {"status":"ok","figures":N}
curl -s https://$host/metrics | head     # Prometheus counters

# one figure, then its files
id=$(curl -s -X POST https://$host/mcp \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}' \
  -D - -o /dev/null | grep -i mcp-session-id | tr -d '\r' | cut -d' ' -f2)
```

An MCP session needs the handshake; for a smoke test it is easier to call the tool from Python:

```python
import asyncio
from fastmcp import Client


async def main():
    async with Client("https://insee.example.com/mcp") as c:
        r = await c.call_tool("render_bars", {...})
        print(r.structured_content["urls"])


asyncio.run(main())
```

## 3. What the deployment guarantees, and what it does not

- **Links survive a restart.** Figures are content-addressed (`/f/<sha1[:12]>.png`), the PVC keeps
  them, and `FIGURE_TTL_HOURS=72` collects the ones nobody asked for. `0` keeps everything.
- **One replica.** Two pods cannot mount the same RWO volume; `strategy: Recreate` makes a rollout
  stop the old pod first. Scaling out requires an object store or an RWX volume, and nothing else.
- **The pod writes nothing outside `/data`.** `readOnlyRootFilesystem: true`, no bytecode, no log
  files. `fsGroup: 1000` is what lets uid 1000 write to the volume — drop it and the first render
  fails with EACCES.
- **A render budget, not just a rate limit.** `MAX_CONCURRENT_RENDERS=2` queues and then refuses with
  a retryable `[BACKEND_UNAVAILABLE, retryable]`; the inherited limiter counts calls per caller but
  cannot see how many are actually rendering.
- **No auth by default.** The server is read-only and public by design. To require a token, create
  the Secret and the Deployment picks it up (the `secretKeyRef` is `optional: true`):

  ```bash
  kubectl -n mcp create secret generic insee-viz-auth --from-literal=AUTH_TOKEN="$(openssl rand -hex 24)"
  kubectl -n mcp rollout restart deploy/insee-viz
  ```

  Clients then need `Authorization: Bearer <token>`. OAuth 2.1 is a gateway concern: terminate it in
  front and leave this as the inner lock.
- **TLS.** `spec.tls` references `insee-viz-tls`; create it with cert-manager or your own certificate.

## 4. Register the connector

ChatGPT (Business/Enterprise/Edu, web) and Claude both take a remote MCP server URL:

```json
{"mcpServers": {"insee-viz": {"type": "http", "url": "https://insee.example.com/mcp"}}}
```

The MCP App viewer renders in the conversation; a client without the extension still gets the
`ImageContent` PNG and the `/f/<id>` permalink in the tool result.

## 5. Sizing

A render is ~10 ms of Python plus ~150 ms of `rsvg-convert` at 1840 px; a national choropleth is the
expensive case (≈200 KB SVG). With `MAX_CONCURRENT_RENDERS=2`, one CPU is enough for a few figures a
minute; the 2 CPU limit in the manifest leaves headroom for a burst without throttling the semaphore.

## 6. Troubleshooting

| Symptom | Cause |
|---|---|
| Every request answers 421 | `ALLOWED_HOSTS` does not contain the Ingress hostname |
| Rate limiting hits everyone at once | `TRUSTED_PROXY_HOSTS` does not include the Ingress controller |
| First render fails with EACCES | `fsGroup: 1000` missing on the pod security context |
| `/f/<id>.png` is 404 but `.svg` works | no `rsvg-convert` in the image, or the rasteriser failed (the log names the file) |
| Links open on the wrong host | `PUBLIC_BASE_URL` set to the wrong origin, or the proxy does not forward the real scheme/host |
| A permalink 404s after a restart | the PVC was replaced, or the TTL swept the figure |
