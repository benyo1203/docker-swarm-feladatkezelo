# Feladatkezelő – Docker Swarm projektfeladat

Egyszerű, többkonténeres **feladatkezelő (to-do) webalkalmazás**, amely Docker Swarm
stackként fut. A felhasználó a böngészőben feladatokat vehet fel, jelölhet késznek,
törölhet, és ezek PostgreSQL adatbázisban tárolódnak.

## Architektúra

```
          Internet (böngésző, mobilnet)
                     │  https://xxxx.trycloudflare.com
                     ▼
            ┌──────────────────┐
            │  cloudflared     │  (a hoston fut, Quick Tunnel)
            └────────┬─────────┘
                     │ http://localhost:8080
  ═══════════════════╪═══════════ Docker Swarm (stack: projekt) ════════════
                     ▼  ingress routing mesh (csak ez a port publikált)
     frontend-net ┌──────────────────────────┐
     (overlay)    │ frontend  (nginx) ×2     │  statikus UI + reverse proxy
                  └────────────┬─────────────┘
                               │ http://backend:5000   (név szerinti elérés)
     backend-net  ┌────────────▼─────────────┐
     (overlay,    │ backend  (Flask API) ×2  │  üzleti logika, REST API
      internal)   └────────────┬─────────────┘
                               │ db:5432
                  ┌────────────▼─────────────┐      ┌──────────────────────┐
                  │ db  (PostgreSQL 16) ×1   │──────│ volume: db-data      │
                  └──────────────────────────┘      └──────────────────────┘
                     jelszó: Docker secret (db_password)
```

| Service    | Image                                       | Replika | Szerep |
|------------|---------------------------------------------|---------|--------|
| `frontend` | `<user>/feladatkezelo-frontend:1.0.0` (saját) | 2 | Felhasználói felület, HTTP belépési pont, `/api/*` továbbítása a backendnek |
| `backend`  | `<user>/feladatkezelo-backend:1.0.0` (saját)  | 2 | REST API (Flask + gunicorn), állapotmentes |
| `db`       | `postgres:16.6-alpine`                        | 1 | Tartós adattárolás named volume-on |

### API

| Metódus | Útvonal              | Leírás |
|---------|----------------------|--------|
| GET     | `/api/tasks`         | Feladatok listája (+ melyik replika válaszolt: `served_by`) |
| POST    | `/api/tasks`         | Új feladat: `{"title": "..."}` |
| PATCH   | `/api/tasks/<id>`    | Kész/nem kész váltása |
| DELETE  | `/api/tasks/<id>`    | Törlés |
| GET     | `/api/health`        | Liveness (Swarm healthcheck) |
| GET     | `/api/ready`         | Readiness (adatbázis-kapcsolattal együtt) |

## Követelmények teljesítése

| Követelmény | Megvalósítás |
|---|---|
| Saját Dockerfile és image | `backend/Dockerfile`, `frontend/Dockerfile` |
| Rögzített image-verziók | `python:3.12.8-slim`, `nginx:1.27.3-alpine`, `postgres:16.6-alpine`, saját image-ek `:1.0.0` taggel, Python csomagok `==` verzióval |
| Swarm stackfájl, ≥3 service | `stack.yml`: frontend, backend, db |
| Overlay hálózat | `frontend-net`, `backend-net` (utóbbi `internal: true`) |
| Tartós volume | `db-data` → `/var/lib/postgresql/data` |
| Név alapú kommunikáció | `http://backend:5000`, `DB_HOST=db` (Swarm beépített DNS) |
| Csak a szükséges port publikált | csak `frontend` 8080 → 80 |
| Állapotmentes service ≥2 replikával | `frontend` ×2, `backend` ×2 |
| Healthcheck + újraindítási szabály | mindhárom service-en `healthcheck` és `restart_policy` |
| Titokkezelés | `db_password` Docker secret, a repóban nincs jelszó |

## Előfeltételek

- Docker Engine 24+ (Linuxon) vagy Docker Desktop (Windows/macOS)
- Docker Hub fiók (vagy GHCR)
- `cloudflared` a nyilvános eléréshez

## Build és feltöltés registrybe

A `docker stack deploy` **nem buildel**, ezért az image-eket előbb registrybe kell tenni.

```bash
docker login
export DOCKER_USER=<docker-hub-felhasznalonev>
./scripts/build-push.sh 1.0.0
```

## Telepítés Swarmba

```bash
docker swarm init                       # egyszer, a manager node-on
docker node ls

# adatbázis jelszó secretként (nem kerül fájlba / gitbe)
openssl rand -base64 24 | tr -d '\n' | docker secret create db_password -

export DOCKER_USER=<docker-hub-felhasznalonev>
docker stack deploy -c stack.yml projekt
docker stack services projekt
docker stack ps projekt
```

(Ugyanez egy lépésben: `./scripts/deploy.sh`.)

### Windows / PowerShell

A `.sh` scriptek bash-t igényelnek (WSL Ubuntu vagy Git Bash). PowerShellben a megfelelő parancsok:

```powershell
$env:DOCKER_USER = "<docker-hub-felhasznalonev>"
docker build -t "$env:DOCKER_USER/feladatkezelo-backend:1.0.0" ./backend
docker build -t "$env:DOCKER_USER/feladatkezelo-frontend:1.0.0" ./frontend
docker push "$env:DOCKER_USER/feladatkezelo-backend:1.0.0"
docker push "$env:DOCKER_USER/feladatkezelo-frontend:1.0.0"

docker swarm init
# a jelszót fájlon át adjuk át, mert a PowerShell pipe CRLF-et fűzne a végére
$pw = [guid]::NewGuid().ToString("N")
[IO.File]::WriteAllText("$PWD\pw.txt", $pw)
docker secret create db_password .\pw.txt
Remove-Item .\pw.txt

docker stack deploy -c stack.yml projekt
```

Ha WSL-ben a scriptek `\r` hibát adnak: `sed -i 's/\r$//' scripts/*.sh`

Az alkalmazás: <http://localhost:8080>

## Nyilvános elérés (Cloudflare Quick Tunnel)

```bash
~/cloudflared tunnel --url http://localhost:8080
```

A kiírt `https://<valami>.trycloudflare.com` címet mobilinternetről is meg kell nyitni.
Nyilvános URL: a Quick Tunnel címe minden indításkor új, ezért a bemutatón élőben indítom, és ott adom meg.
Tesztelés közben használt (már nem élő) cím: `https://witnesses-injuries-centuries-liz.trycloudflare.com`

## Tesztek

A parancsok egyben: `./scripts/tests.sh`

1. **Funkcionális:** a felületen új feladat felvétele, majd az oldal frissítése után megjelenik.
2. **Skálázás:** `docker service scale projekt_backend=3` → `docker service ls` 3/3.
3. **Hibatűrés:** `docker kill <egy backend konténer>` → `docker service ps projekt_backend`
   mutatja a `Failed` régi taskot és az új `Running` taskot (a Swarm pótolta).
4. **Perzisztencia:** `docker service update --force projekt_db` (új DB konténer) →
   a korábbi feladatok továbbra is megvannak, mert a `projekt_db-data` volume megmaradt.
5. **Külső elérés:** a trycloudflare URL megnyitása mobilnetről.

## Leállítás

```bash
docker stack rm projekt          # a volume megmarad
# docker volume rm projekt_db-data   # csak ha az adatot is törölni akarod
# a cloudflared folyamatot Ctrl+C-vel állítsd le a bemutató után
```

## Ismert korlátozások

- Egy node-on fut: a hibatűrés csak konténer-/taskszintű, node kiesés ellen nem véd.
- Az adatbázis egy példányban fut, a volume helyi, ezért a `db` a manager node-hoz van kötve
  (`placement.constraints`). Több node esetén megosztott tároló kellene.
- A trycloudflare URL ideiglenes, minden indításkor új címet ad, és csak addig él,
  amíg a gép és a tunnel fut.
- Nincs felhasználókezelés/bejelentkezés (demo alkalmazás).
