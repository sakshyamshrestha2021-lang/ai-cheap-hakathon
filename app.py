import json
import sqlite3
from datetime import datetime
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session

app = Flask(__name__)
app.secret_key = "nexus-arena-hackathon-key"

DB_PATH = Path(__file__).with_name("arena.db")

ALLOWED_GAMES = [
    "PUBG Mobile",
    "Free Fire",
    "Call of Duty",
    "Counter-Strike 2",
]

SEED_TOURNAMENTS = [
    (1, "Nepal CS2 Major", "Counter-Strike 2", "Rs. 50,000", 16, 12, "Open", "+977-9800000001"),
    (2, "PUBG Mobile Rush Cup", "PUBG Mobile", "Rs. 60,000", 25, 21, "Open", "+977-9800000002"),
    (3, "Free Fire Clash Series", "Free Fire", "Rs. 25,000", 24, 24, "Full", "+977-9800000003"),
    (4, "COD Mobile Showdown", "Call of Duty", "Rs. 35,000", 16, 10, "Open", "+977-9800000004"),
    (5, "CS2 Dust II Invitational", "Counter-Strike 2", "Rs. 40,000", 16, 14, "Open", "+977-9800000005"),
    (6, "Erangel Squad Night", "PUBG Mobile", "Rs. 45,000", 20, 15, "Open", "+977-9800000006"),
    (7, "Bermuda Blast Cup", "Free Fire", "Rs. 20,000", 32, 18, "Open", "+977-9800000007"),
    (8, "COD Search & Destroy", "Call of Duty", "Rs. 30,000", 16, 16, "Full", "+977-9800000008"),
    (9, "CS2 2v2 Wingman", "Counter-Strike 2", "Rs. 15,000", 16, 9, "Open", "+977-9800000009"),
    (10, "PUBG TDM Knockout", "PUBG Mobile", "Rs. 18,000", 32, 22, "Open", "+977-9800000010"),
    (11, "Free Fire Custom Room", "Free Fire", "Rs. 12,000", 48, 35, "Open", "+977-9800000011"),
    (12, "COD Warzone Ops", "Call of Duty", "Rs. 50,000", 20, 11, "Open", "+977-9800000012"),
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tournaments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                game TEXT NOT NULL,
                prize TEXT NOT NULL,
                slots INTEGER NOT NULL,
                registered INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'Open',
                host_phone TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tournament_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                joined_at TEXT NOT NULL,
                FOREIGN KEY (tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE
            )
        """)
        count = conn.execute("SELECT COUNT(*) FROM tournaments").fetchone()[0]
        if count == 0:
            conn.executemany(
                """
                INSERT INTO tournaments (id, title, game, prize, slots, registered, status, host_phone)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                SEED_TOURNAMENTS,
            )
            for tid, _title, _game, _prize, _slots, reg, _status, _phone in SEED_TOURNAMENTS:
                rows = [(tid, f"Seeded Squad {i}", "Seeded") for i in range(1, reg + 1)]
                conn.executemany(
                    "INSERT INTO players (tournament_id, name, joined_at) VALUES (?, ?, ?)",
                    rows,
                )


def load_tournaments(ids=None, game_filter="", query=""):
    sql = "SELECT * FROM tournaments WHERE 1=1"
    params = []

    if ids is not None:
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        sql += f" AND id IN ({placeholders})"
        params.extend(ids)

    if game_filter in ALLOWED_GAMES:
        sql += " AND game = ?"
        params.append(game_filter)

    if query:
        sql += " AND (LOWER(title) LIKE ? OR LOWER(game) LIKE ?)"
        like = f"%{query}%"
        params.extend([like, like])

    sql += " ORDER BY id DESC"

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
        player_rows = conn.execute(
            "SELECT tournament_id, name, joined_at FROM players ORDER BY id ASC"
        ).fetchall()

    players_by_tid = {}
    for p in player_rows:
        players_by_tid.setdefault(p["tournament_id"], []).append(
            {"name": p["name"], "joined_at": p["joined_at"]}
        )

    result = []
    for r in rows:
        item = dict(r)
        item["players"] = players_by_tid.get(r["id"], [])
        result.append(item)
    return result


@app.route("/mode/<new_mode>", methods=["POST"])
def switch_mode(new_mode):
    if new_mode in ("player", "host"):
        session["mode"] = new_mode
    return redirect(request.referrer or url_for("index"))


@app.route("/")
def index():
    mode = session.get("mode", "player")
    tab = request.args.get("tab", "all")
    query = request.args.get("q", "").strip().lower()
    game_filter = request.args.get("game", "").strip()

    registered_ids = session.get("registered_ids", [])
    hosted_ids = session.get("hosted_ids", [])
    active_ids = registered_ids if mode == "player" else hosted_ids

    filtered = load_tournaments(
        ids=active_ids if tab == "my" else None,
        game_filter=game_filter,
        query=query,
    )
    my_count = len(load_tournaments(ids=active_ids))

    return render_template(
        "index.html",
        tournaments=filtered,
        games=ALLOWED_GAMES,
        query=query,
        selected_game=game_filter,
        mode=mode,
        tab=tab,
        my_count=my_count,
        registered_ids=registered_ids,
        saved_player_name=session.get("player_name", ""),
    )


@app.route("/create", methods=["POST"])
def create():
    if session.get("mode") != "host":
        return redirect(url_for("index"))

    game = request.form["game"]
    if game not in ALLOWED_GAMES:
        game = ALLOWED_GAMES[0]

    slots = max(2, int(request.form["slots"]))
    title = request.form["title"].strip()
    prize = request.form["prize"].strip()
    host_phone = request.form.get("host_phone", "").strip()

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO tournaments (title, game, prize, slots, registered, status, host_phone)
            VALUES (?, ?, ?, ?, 0, 'Open', ?)
            """,
            (title, game, prize, slots, host_phone),
        )
        new_id = cur.lastrowid

    hosted_ids = session.get("hosted_ids", [])
    hosted_ids.append(new_id)
    session["hosted_ids"] = hosted_ids

    return redirect(request.referrer or url_for("index"))


@app.route("/register/<int:tid>", methods=["POST"])
def register(tid):
    player_name = request.form.get("player_name", "").strip()
    if not player_name:
        return redirect(request.referrer or url_for("index"))

    session["player_name"] = player_name
    registered_ids = session.get("registered_ids", [])

    if tid not in registered_ids:
        with get_db() as conn:
            row = conn.execute(
                "SELECT slots, registered FROM tournaments WHERE id = ?", (tid,)
            ).fetchone()
            if row and row["registered"] < row["slots"]:
                new_reg = row["registered"] + 1
                new_status = "Full" if new_reg >= row["slots"] else "Open"
                conn.execute(
                    "UPDATE tournaments SET registered = ?, status = ? WHERE id = ?",
                    (new_reg, new_status, tid),
                )
                conn.execute(
                    "INSERT INTO players (tournament_id, name, joined_at) VALUES (?, ?, ?)",
                    (tid, player_name, datetime.now().strftime("%H:%M")),
                )
                registered_ids.append(tid)
                session["registered_ids"] = registered_ids

    return redirect(request.referrer or url_for("index"))


@app.route("/delete/<int:tid>", methods=["POST"])
def delete(tid):
    if session.get("mode") != "host":
        return redirect(url_for("index"))

    with get_db() as conn:
        conn.execute("DELETE FROM tournaments WHERE id = ?", (tid,))

    session["hosted_ids"] = [i for i in session.get("hosted_ids", []) if i != tid]
    session["registered_ids"] = [i for i in session.get("registered_ids", []) if i != tid]
    return redirect(request.referrer or url_for("index"))


@app.route("/api/state")
def api_state():
    return app.response_class(
        response=json.dumps(load_tournaments(), indent=2),
        mimetype="application/json",
    )


init_db()

if __name__ == "__main__":
    app.run(debug=True)
