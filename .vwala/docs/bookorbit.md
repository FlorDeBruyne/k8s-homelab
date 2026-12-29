# BookOrbit

Self-hosted ebook/audiobook library ([bookorbit/bookorbit](https://github.com/bookorbit/bookorbit)), reachable internally at `http://bookorbit.homelab.local:30300` (direct NodePort `bookorbit-direct`; `APP_URL` must match exactly, including the port) (namespace `bookorbit`). The image is pinned to `3.14.0` (GHCR tags have no `v` prefix, unlike the GitHub release names); bump it in `apps/bookorbit/deployment.yaml`.

## Storage decisions

- **Books**: the NAS (`192.168.100.208:/mnt/nas01/files/books`) is the permanent home. BookOrbit mounts it read-only, because upstream supports network libraries only that way, so enable **Read-only library** on the NAS library.
- **New books** (Book Radar, Library Dock, uploads) land on a 20Gi local Longhorn volume mounted at `/incoming`. The `bookorbit-archiver` CronJob runs every hour (on the hour, Brussels time) and moves files untouched for 10+ minutes to the NAS with `rsync --remove-source-files`. A local file is deleted only after a successful copy. If the NAS is down the job fails, nothing is lost, and the next hourly run tries again. The job is pinned to the BookOrbit pod's node because the volume is ReadWriteOnce.
- Use two libraries: `/books` (NAS, read-only) and `/incoming` (local, writable, where new books are filed). Books show up in `/books` after the next scan once moved.
- **Postgres**: `pgvector/pgvector:pg18-trixie` StatefulSet on a 10Gi Longhorn volume. Upstream requires the database on local storage and needs the `pgvector`, `pg_trgm` and `uuid-ossp` extensions, so the NAS Postgres was not used.
- **/data** (covers, caches): 5Gi Longhorn volume. Writable, so it must not be on NFS.
- RustFS/S3 is not used: BookOrbit has no object-storage support.

## Morning newspaper pilot

The [Morning newspaper app](https://github.com/FlorDeBruyne/morning-newspaper) lives in its own repo. Its Kubernetes CronJob is in this repo and is suspended at `06:00 Europe/Brussels`. The app currently builds a synthetic edition for testing the cluster-to-BookOrbit handoff.

Run the pilot on demand:

```bash
kubectl -n bookorbit create job --from=cronjob/morning-newspaper morning-newspaper-test-$(date +%s)
```

The job writes into `/incoming/morning-newspaper/`, with a separate folder per edition. BookOrbit's Incoming library watches this path. The hourly archiver skips this subtree so the same issue stays in the library where it was imported. For Kobo delivery, use a Smart Scope with **Title → contains → Morning newspaper** and **Sync to Kobo** enabled.

## Before first sync

1. On the NAS, create the dataset/folder `/mnt/nas01/files/books` and export it over NFS to `192.168.100.128/28` (same as the existing exports). Do **not** tick Read-only on the share: the archiver needs to write, and BookOrbit's read-only mount is enforced on the cluster side. Set Mapall User to `root`. The pod stays in `ContainerCreating` until the export exists.
2. Add `bookorbit.homelab.local` to your DNS/hosts, pointing at the ingress.
3. Open the URL and finish setup with `SETUP_BOOTSTRAP_TOKEN`: `sops -d apps/bookorbit/secrets.sops.yaml`.
4. Create a library at `/books` and turn on **Read-only library**. Create a second library at `/incoming` (writable) for new books and point Book Radar at it.

## Optional

Keys such as `AI_ENCRYPTION_KEY` or `EMAIL_ENCRYPTION_KEY` are not set. Add them to `bookorbit-secrets` and the deployment when you enable those features. For a public hostname, add an ingress rule and Cloudflare Tunnel route, and update `APP_URL`.

The `/incoming` volume is root-owned when first created, and BookOrbit (UID 1000) only fixes ownership under `/data`, so filing into the `Incoming` library failed with `EACCES`. The init container `fix-incoming-permissions` makes it owned by 1000:1000 on every start.

Kobo library sync answers with a large response header, so the BookOrbit ingress sets `proxy-buffer-size: 128k`; the default makes nginx return 502 (`upstream sent too big header`) and the Kobo shows "Sync Failed". If the Kobo still fails, look for that line in the ingress-nginx controller log.

**Kobo downloads need the direct NodePort (`:30300`), not the ingress.** A Kobo leaves the port out of its `Host` header, and ingress-nginx adds `X-Forwarded-Port: 80`, so BookOrbit built download URLs as `http://bookorbit.homelab.local/...` (port 80, where nothing listens): the Kobo synced the library fine but the file download stalled and never reached the ingress. Via the `bookorbit-direct` Service there are no forwarded headers, so BookOrbit falls back to `APP_URL` (`http://bookorbit.homelab.local:30300`). Put that origin, plus `/api/v1/kobo/<token>`, in the Kobo's `api_endpoint`, and use it in the browser too. The ingress rule for BookOrbit is still there but not used for Kobo.

## Book Radar (requests and downloads)

BookOrbit only orchestrates: it searches indexers and hands downloads to a client.

- **qBittorrent** runs as a sidecar container in the BookOrbit pod (`http://qbittorrent.homelab.local:30080`). It shares the 50Gi `/downloads` volume with BookOrbit; that volume is ReadWriteOnce, which is why both share a pod. BookOrbit reaches it at `localhost:8080`, and no path mapping is needed.
- **Prowlarr** is a separate deployment (`http://prowlarr.homelab.local:30080`, in-cluster `http://prowlarr:9696`).
- `BOOK_REQUEST_ENCRYPTION_KEY` (secret `bookorbit-request-key`) is required before BookOrbit can save indexer or download-client credentials. Keep a copy of the key: losing it makes saved credentials unreadable.
- **No indexers are configured and no VPN is set up.** You choose and add indexers in Prowlarr. Only download content you have the right to. A torrent client without a VPN exposes your home IP to the swarm; adding a VPN sidecar (for example gluetun) needs your provider's details.

qBittorrent's WebUI answers `401 Unauthorized` behind the NodePort ingress, because it compares the Host header's port (30080) with its own (8080). A ConfigMap init script (`qbittorrent-webui.sh`, run by the image's `custom-cont-init.d`) sets `HostHeaderValidation=false` and `SecureCookie=false` (the site is plain http) on every start. CSRF protection stays on.

### Set up after deploy

1. Add Pi-hole records for `qbittorrent.homelab.local` and `prowlarr.homelab.local` (same IP as BookOrbit).
2. qBittorrent: get the temporary admin password from `kubectl -n bookorbit logs deploy/bookorbit -c qbittorrent`, log in, and set a real password. Set the default save path to `/downloads`.
3. Prowlarr: create the login on first visit, then add your indexers.
4. BookOrbit: in Settings add Prowlarr (`http://prowlarr:9696` plus its API key) and qBittorrent (`http://localhost:8080`, your credentials). Point filing at the `/incoming` library.
