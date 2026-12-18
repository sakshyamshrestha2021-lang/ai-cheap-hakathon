from flask import Flask, render_template, request, redirect, url_for, session

app = Flask(__name__)
app.secret_key = "nexus-arena-hackathon-key"

ALLOWED_GAMES = [
    "PUBG Mobile",
    "Free Fire",
    "Call of Duty",
    "Counter-Strike 2",
]

tournaments = [
    {"id": 1, "title": "Nepal CS2 Major", "game": "Counter-Strike 2", "prize": "Rs. 50,000", "slots": 16, "registered": 12, "status": "Open"},
    {"id": 2, "title": "PUBG Mobile Rush Cup", "game": "PUBG Mobile", "prize": "Rs. 60,000", "slots": 25, "registered": 21, "status": "Open"},
    {"id": 3, "title": "Free Fire Clash Series", "game": "Free Fire", "prize": "Rs. 25,000", "slots": 24, "registered": 24, "status": "Full"},
    {"id": 4, "title": "COD Mobile Showdown", "game": "Call of Duty", "prize": "Rs. 35,000", "slots": 16, "registered": 10, "status": "Open"},
    {"id": 5, "title": "CS2 Dust II Invitational", "game": "Counter-Strike 2", "prize": "Rs. 40,000", "slots": 16, "registered": 14, "status": "Open"},
    {"id": 6, "title": "Erangel Squad Night", "game": "PUBG Mobile", "prize": "Rs. 45,000", "slots": 20, "registered": 15, "status": "Open"},
    {"id": 7, "title": "Bermuda Blast Cup", "game": "Free Fire", "prize": "Rs. 20,000", "slots": 32, "registered": 18, "status": "Open"},
    {"id": 8, "title": "COD Search & Destroy", "game": "Call of Duty", "prize": "Rs. 30,000", "slots": 16, "registered": 16, "status": "Full"},
    {"id": 9, "title": "CS2 2v2 Wingman", "game": "Counter-Strike 2", "prize": "Rs. 15,000", "slots": 16, "registered": 9, "status": "Open"},
    {"id": 10, "title": "PUBG TDM Knockout", "game": "PUBG Mobile", "prize": "Rs. 18,000", "slots": 32, "registered": 22, "status": "Open"},
    {"id": 11, "title": "Free Fire Custom Room", "game": "Free Fire", "prize": "Rs. 12,000", "slots": 48, "registered": 35, "status": "Open"},
    {"id": 12, "title": "COD Warzone Ops", "game": "Call of Duty", "prize": "Rs. 50,000", "slots": 20, "registered": 11, "status": "Open"},
]

next_id = 13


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

    if tab == "my":
        my_ids = registered_ids if mode == "player" else hosted_ids
        filtered = [t for t in tournaments if t["id"] in my_ids]
    else:
        filtered = tournaments

    if game_filter in ALLOWED_GAMES:
        filtered = [t for t in filtered if t["game"] == game_filter]
    if query:
        filtered = [
            t for t in filtered
            if query in t["title"].lower() or query in t["game"].lower()
        ]

    my_count = len([t for t in tournaments if t["id"] in (registered_ids if mode == "player" else hosted_ids)])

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
    )


@app.route("/create", methods=["POST"])
def create():
    global next_id
    if session.get("mode") != "host":
        return redirect(url_for("index"))

    game = request.form["game"]
    if game not in ALLOWED_GAMES:
        game = ALLOWED_GAMES[0]

    slots = max(2, int(request.form["slots"]))
    new_id = next_id
    tournaments.insert(0, {
        "id": new_id,
        "title": request.form["title"].strip(),
        "game": game,
        "prize": request.form["prize"].strip(),
        "slots": slots,
        "registered": 0,
        "status": "Open",
    })
    next_id += 1

    hosted_ids = session.get("hosted_ids", [])
    hosted_ids.append(new_id)
    session["hosted_ids"] = hosted_ids

    return redirect(request.referrer or url_for("index"))


@app.route("/register/<int:tid>", methods=["POST"])
def register(tid):
    registered_ids = session.get("registered_ids", [])
    for t in tournaments:
        if t["id"] == tid and t["registered"] < t["slots"] and tid not in registered_ids:
            t["registered"] += 1
            if t["registered"] == t["slots"]:
                t["status"] = "Full"
            registered_ids.append(tid)
            session["registered_ids"] = registered_ids
            break
    return redirect(request.referrer or url_for("index"))


@app.route("/delete/<int:tid>", methods=["POST"])
def delete(tid):
    global tournaments
    if session.get("mode") != "host":
        return redirect(url_for("index"))

    tournaments = [t for t in tournaments if t["id"] != tid]
    session["hosted_ids"] = [i for i in session.get("hosted_ids", []) if i != tid]
    session["registered_ids"] = [i for i in session.get("registered_ids", []) if i != tid]
    return redirect(request.referrer or url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
