#!/usr/bin/env bash
# Run after roomfit.art DNS points at this VPS.
set -euo pipefail
certbot certonly --non-interactive --agree-tos --register-unsafely-without-email --webroot -w /var/lib/roomfit/acme \
  --cert-name roomfit.art -d roomfit.art -d www.roomfit.art -d platform.roomfit.art
cp /opt/roomfit/deploy/nginx-domains-https.conf /etc/nginx/sites-available/roomfit-domains
nginx -t && systemctl reload nginx
install -m 700 /opt/roomfit/deploy/certificate-reload.sh /etc/letsencrypt/renewal-hooks/deploy/roomfit-reload.sh
echo "Let's Encrypt active"
