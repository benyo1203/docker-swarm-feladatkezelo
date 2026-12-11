#!/usr/bin/env bash
# Swarm inicializálás (ha kell), secret létrehozás (ha kell), stack telepítés.
# Használat:  DOCKER_USER=<felhasznalonev> ./scripts/deploy.sh
set -euo pipefail
: "${DOCKER_USER:?Allitsd be: export DOCKER_USER=<docker hub felhasznalonev>}"
export TAG="${TAG:-1.0.0}"

if [ "$(docker info --format '{{.Swarm.LocalNodeState}}')" != "active" ]; then
  docker swarm init
fi

if ! docker secret inspect db_password >/dev/null 2>&1; then
  # Véletlen jelszó generálása; sehol nem kerül a repositoryba
  openssl rand -base64 24 | tr -d '\n' | docker secret create db_password -
fi

docker stack deploy -c stack.yml projekt
docker stack services projekt
