#!/usr/bin/env bash
# A kötelező tesztek parancsai sorban. Futtatás a manager node-on.
set -euo pipefail
URL="${URL:-http://localhost:8080}"

echo "== 1) Funkcionális teszt: adat rögzítése és visszaolvasása"
curl -s -X POST -H 'Content-Type: application/json' \
     -d '{"title":"Teszt feladat"}' "$URL/api/tasks"; echo
curl -s "$URL/api/tasks"; echo

echo "== 2) Skálázás: backend 2 -> 3 replika"
docker service scale projekt_backend=3
docker service ls
docker service ps projekt_backend

echo "== 3) Hibatűrés: egy backend konténer leállítása"
CID=$(docker ps -q -f name=projekt_backend | head -n1)
echo "Leállítom: $CID"
docker kill "$CID"
sleep 20
docker service ps projekt_backend   # a régi task "Failed/Shutdown", helyette új "Running"

echo "== 4) Perzisztencia: adatbázis konténer újralétrehozása"
docker service update --force projekt_db
sleep 10
docker service ps projekt_db
curl -s "$URL/api/tasks"; echo      # a korábban felvett feladatok megvannak
docker volume ls | grep db-data
