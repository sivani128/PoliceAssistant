#!/usr/bin/env bash
# Prepares .env for GitHub Codespaces: generates secrets and points the
# frontend at the Codespace's public API address. Safe to run more than once.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -z "${CODESPACE_NAME:-}" ]; then
  echo "Not running in GitHub Codespaces — nothing to do."; exit 0
fi

DOMAIN="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
FRONT="https://${CODESPACE_NAME}-3000.${DOMAIN}"
API="https://${CODESPACE_NAME}-8000.${DOMAIN}/api/v1"

if [ ! -f .env ]; then
  cp .env.example .env
  JWT=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
  KEK=$(python3 -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())")
  sed -i "s#^JWT_SECRET=.*#JWT_SECRET=${JWT}#; s#^KEK_BASE64=.*#KEK_BASE64=${KEK}#" .env
fi
sed -i "s#^CORS_ORIGINS=.*#CORS_ORIGINS=[\"${FRONT}\"]#; s#^NEXT_PUBLIC_API_URL=.*#NEXT_PUBLIC_API_URL=${API}#" .env

# The browser calls the API from the app's origin, so the API port must be reachable
# without GitHub's login redirect. It still requires a PoliceAssistant login. Demo data only.
gh codespace ports visibility 8000:public -c "$CODESPACE_NAME" >/dev/null 2>&1 \
  && echo "Port 8000 set to public." \
  || echo "!! Could not set port 8000 public automatically. In the PORTS tab: right-click 8000 → Port Visibility → Public."

echo
echo "Ready. App will be at: ${FRONT}"
echo "Next:  docker compose up --build   (demo users are created automatically)"
