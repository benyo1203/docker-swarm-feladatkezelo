"""Feladatkezelő REST API (Flask + PostgreSQL).

Állapotmentes szolgáltatás: semmit nem tárol helyben, minden adat az
adatbázisban van, ezért tetszőleges számú replikában futtatható.
"""
import os
import socket

import psycopg
from flask import Flask, jsonify, request

app = Flask(__name__)

DB_HOST = os.getenv("DB_HOST", "db")          # a Swarm service neve = DNS név
DB_NAME = os.getenv("DB_NAME", "tasks")
DB_USER = os.getenv("DB_USER", "tasks")
DB_PASSWORD_FILE = os.getenv("DB_PASSWORD_FILE", "/run/secrets/db_password")


def read_password() -> str:
    """A jelszót Docker secretből olvassuk, nem környezeti változóból."""
    with open(DB_PASSWORD_FILE, encoding="utf-8") as f:
        return f.read().strip()


def get_conn():
    return psycopg.connect(
        host=DB_HOST, dbname=DB_NAME, user=DB_USER,
        password=read_password(), connect_timeout=3,
    )


_schema_ready = False


def ensure_schema() -> None:
    """Első kéréskor létrehozza a táblát (ha még nincs).

    Szándékosan NEM induláskor fut: így a backend akkor is elindul, ha az
    adatbázis még nem kész, és a Swarm nem indítja újra feleslegesen.
    """
    global _schema_ready
    if _schema_ready:
        return
    with get_conn() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS tasks (
                   id SERIAL PRIMARY KEY,
                   title TEXT NOT NULL,
                   done BOOLEAN NOT NULL DEFAULT FALSE,
                   created_at TIMESTAMPTZ NOT NULL DEFAULT now()
               )"""
        )
    _schema_ready = True


@app.errorhandler(psycopg.OperationalError)
def db_unavailable(exc):
    """Ha az adatbázis épp nem elérhető (pl. újraindul), 503-at adunk."""
    app.logger.warning("Adatbázis nem elérhető: %s", exc)
    return jsonify(error="Az adatbázis átmenetileg nem elérhető"), 503


@app.get("/api/health")
def health():
    """Liveness: a Swarm healthcheck ezt hívja. Csak azt nézi, hogy a
    folyamat él és válaszol. Az adatbázist szándékosan nem ellenőrzi,
    különben egy DB-újraindításkor az összes backend replikát is
    újraindítaná a Swarm."""
    return jsonify(status="ok", host=socket.gethostname())


@app.get("/api/ready")
def ready():
    """Readiness: az adatbázis-kapcsolatot is ellenőrzi (diagnosztikához)."""
    with get_conn() as conn:
        conn.execute("SELECT 1")
    return jsonify(status="ready", host=socket.gethostname())


@app.get("/api/tasks")
def list_tasks():
    ensure_schema()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, done, created_at FROM tasks ORDER BY id DESC"
        ).fetchall()
    tasks = [
        {"id": r[0], "title": r[1], "done": r[2], "created_at": r[3].isoformat()}
        for r in rows
    ]
    # A "served_by" mutatja, melyik backend replika válaszolt -> load balancing látszik
    return jsonify(tasks=tasks, served_by=socket.gethostname())


@app.post("/api/tasks")
def create_task():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    if not title or len(title) > 200:
        return jsonify(error="A cím 1-200 karakter legyen"), 400
    ensure_schema()
    with get_conn() as conn:
        row = conn.execute(
            "INSERT INTO tasks (title) VALUES (%s) RETURNING id", (title,)
        ).fetchone()
    return jsonify(id=row[0], title=title, served_by=socket.gethostname()), 201


@app.patch("/api/tasks/<int:task_id>")
def toggle_task(task_id: int):
    with get_conn() as conn:
        row = conn.execute(
            "UPDATE tasks SET done = NOT done WHERE id = %s RETURNING done", (task_id,)
        ).fetchone()
    if row is None:
        return jsonify(error="Nincs ilyen feladat"), 404
    return jsonify(id=task_id, done=row[0])


@app.delete("/api/tasks/<int:task_id>")
def delete_task(task_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    if cur.rowcount == 0:
        return jsonify(error="Nincs ilyen feladat"), 404
    return "", 204

