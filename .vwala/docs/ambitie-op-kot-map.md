# Ambitie op Kot map hosting

The map uses a public, read-only PMTiles archive on the existing cluster. The nginx workload serves only `/ghent.pmtiles` and `/ghent-YYYYMMDD.pmtiles`; it does not expose a directory listing or an HTTP write API. The browser origin allowed by CORS is `https://jongondernemend.be`. CORS is not authentication: anyone can download the public map. Preview deployments and alternate domains require an explicit CORS change.

The 5 GiB Longhorn claim, a single nginx replica, and ingress for `maps.jongondernemend.be` are reconciled with the application. This is a single point of failure and consumes cluster storage and network bandwidth. The claim size is a starting allocation, not an estimate of extract size. Check Longhorn capacity, replica overhead, backups, node architecture and recovery before activation. A TCP-ready pod does not prove an archive exists or is valid. The upload pod template is deliberately excluded from Kustomize.

## Extract and verify

From the frontend repository, install a trusted, architecture-compatible [go-pmtiles CLI](https://docs.protomaps.com/pmtiles/cli) and inspect its version. The script probes recent official Protomaps daily builds and performs a remote regional extraction, rather than downloading the whole planet. A recent source responded with HTTP 206 and was approximately 140 GB; availability and size change. Select a unique eight-digit publication date; never reuse an already published URL.

On 2026-12-06, a separate local test using go-pmtiles 1.31.2 extracted this bounding box from that day's official build. The resulting roughly 35 MB archive passed `pmtiles verify`, reported MVT tiles, zooms 0–15 and the requested bounds, and recorded OSM replication time `2026-12-06T04:00:00Z`. This is a point-in-time check, not validation of later extracts or every rendered feature.

```sh
VERSION=20261206
./public/tiles/fetch-tiles.sh 3.55,50.95,3.90,51.22 "ghent-$VERSION"
pmtiles show "public/tiles/ghent-$VERSION.pmtiles"
pmtiles show "public/tiles/ghent-$VERSION.pmtiles" --metadata
```

The script extracts to a temporary file and runs `pmtiles verify` before replacing the local output. Inspect the reported bounds, zoom levels, tile type, source date logged by the script and metadata; verification checks archive structure, not geographic correctness, completeness or authenticity. Review the source and Protomaps/OSM licensing and attribution. Record the source date, CLI version, archive size and local SHA-256 for each release. Ensure storage has room for both old and new archives plus the temporary upload.

## Publish a new immutable archive

Only an authorized operator should perform these steps after the GitOps resources are reviewed and reconciled. The map server must be running: the temporary upload pod has required affinity to its node because the claim is ReadWriteOnce. The pod runs as UID/GID 101 with `fsGroup: 101`; first validate Longhorn's ownership and same-node multi-pod mounting in staging. If it cannot mount or write, stop and investigate rather than changing storage permissions blindly. The pod expires after one hour. The namespace and pod-exec permissions permit writes to the claim and must be restricted.

From the cluster repository root, with `VERSION` and `ARCHIVE` set to the verified local archive:

```sh
VERSION=20261206
ARCHIVE=/absolute/path/to/ghent-20261206.pmtiles
kubectl create -f apps/ambitie-op-kot/map-upload-pod.yaml
kubectl -n ambitie-op-kot get pod ambitie-op-kot-map-upload
```

Use the namespace `ambitie-op-kot` in the following commands. Wait for the upload pod to be Ready before continuing. Check that neither the staging path nor the final path exists; do not overwrite a published version.

```sh
kubectl -n ambitie-op-kot wait --for=condition=Ready pod/ambitie-op-kot-map-upload --timeout=120s
kubectl -n ambitie-op-kot exec ambitie-op-kot-map-upload -- sh -c \
  'test ! -e "$1" && test ! -e "$2"' sh "/tiles/.incoming-$VERSION" "/tiles/ghent-$VERSION.pmtiles"
kubectl -n ambitie-op-kot cp "$ARCHIVE" "ambitie-op-kot-map-upload:/tiles/.incoming-$VERSION" -c upload
LOCAL_SHA=$(shasum -a 256 "$ARCHIVE" | awk '{print $1}')
REMOTE_SHA=$(kubectl -n ambitie-op-kot exec ambitie-op-kot-map-upload -c upload -- sha256sum "/tiles/.incoming-$VERSION" | awk '{print $1}')
test -n "$LOCAL_SHA" && test "$LOCAL_SHA" = "$REMOTE_SHA"
```

Stop if any command fails or the hashes differ. After checking the hashes, publish with an exclusive hard link on the same filesystem; `ln` fails if the final name exists. This prevents a partial copy or an overwritten archive from being exposed.

```sh
kubectl -n ambitie-op-kot exec ambitie-op-kot-map-upload -c upload -- sh -c \
  'ln "$1" "$2" && rm "$1"' sh "/tiles/.incoming-$VERSION" "/tiles/ghent-$VERSION.pmtiles"
kubectl -n ambitie-op-kot delete pod ambitie-op-kot-map-upload
```

If publication fails, remove the upload pod and investigate the staged file using an authorized operator. Do not delete the previous archive until the new release and rollback window are verified. Back up or retain a known-good extract; recreating it depends on upstream daily build retention.

## Cloudflare and Vercel activation

1. Review the rendered resources and the impact of reconciliation. Configure a public hostname `maps.jongondernemend.be` on the existing remotely managed Cloudflare Tunnel, targeting the same nginx ingress service used by the API and preserving the incoming hostname. The GitOps ingress alone does not configure Cloudflare DNS or the tunnel.
2. Verify TLS and run a range request through the public route:

   ```sh
   curl -si -H 'Origin: https://jongondernemend.be' -H 'Range: bytes=0-31' "https://maps.jongondernemend.be/ghent-$VERSION.pmtiles"
   curl -si -X OPTIONS -H 'Origin: https://jongondernemend.be' -H 'Access-Control-Request-Method: GET' -H 'Access-Control-Request-Headers: range,if-match' "https://maps.jongondernemend.be/ghent-$VERSION.pmtiles"
   ```

   Expect `206` with 32 bytes, `Content-Range`, `ETag` and the allowed origin, followed by a `204` preflight allowing `Range` and `If-Match`. Confirm Cloudflare preserves range and conditional requests, does not serve a stale or transformed archive, and does not cache errors. Review bandwidth and abuse protection; Cloudflare tunnel limits and traffic policies apply.
3. Set Vercel production `NEXT_PUBLIC_MAP_TILES_URL` to `https://maps.jongondernemend.be/ghent-YYYYMMDD.pmtiles` for the published version and redeploy. The frontend build downloads pinned, checksum-verified glyphs and v4 sprites; it needs network access to GitHub. Verify the map, labels, icons, attribution and browser console on the production origin. Vercel environment changes require a new build.
4. On subsequent updates, publish a new immutable version, validate it, and redeploy with its new URL. Roll back by redeploying the previous URL. Keep old versions available while older frontend deployments or clients may still request them.

No cluster, Cloudflare or Vercel activation has been performed by these manifests or this runbook. Local tests do not establish end-to-end tunnel behavior, Longhorn access, archive correctness, or production readiness.
