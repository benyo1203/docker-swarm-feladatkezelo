#!/usr/bin/env bash
# Image-ek buildelése és feltöltése Docker Hubra.
# Használat:  DOCKER_USER=<felhasznalonev> ./scripts/build-push.sh [TAG]
set -euo pipefail
: "${DOCKER_USER:?Allitsd be: export DOCKER_USER=<docker hub felhasznalonev>}"
TAG="${1:-1.0.0}"

docker build -t "$DOCKER_USER/feladatkezelo-backend:$TAG"  ./backend
docker build -t "$DOCKER_USER/feladatkezelo-frontend:$TAG" ./frontend

docker push "$DOCKER_USER/feladatkezelo-backend:$TAG"
docker push "$DOCKER_USER/feladatkezelo-frontend:$TAG"
