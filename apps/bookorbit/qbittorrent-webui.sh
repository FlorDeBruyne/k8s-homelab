#!/bin/sh
# Runs before qBittorrent starts (linuxserver custom-cont-init.d). The ingress
# reaches the WebUI on port 30080 while qBittorrent listens on 8080, so its
# Host-header validation answers 401 "Unauthorized"; the site is plain http, so
# secure cookies would also be dropped by the browser. Idempotent.
CONF=/config/qBittorrent/qBittorrent.conf
mkdir -p /config/qBittorrent
[ -f "$CONF" ] || printf '[LegalNotice]\nAccepted=true\n\n[WebUI]\n' > "$CONF"
for kv in HostHeaderValidation=false SecureCookie=false; do
  key=${kv%%=*}
  if grep -q "^$key=" "$CONF"; then
    sed -i "s/^$key=.*/$kv/" "$CONF"
  elif grep -q '^\[WebUI\]' "$CONF"; then
    sed -i "/^\[WebUI\]/a $kv" "$CONF"
  else
    printf '\n[WebUI]\n%s\n' "$kv" >> "$CONF"
  fi
done
chown -R 1000:1000 /config/qBittorrent
