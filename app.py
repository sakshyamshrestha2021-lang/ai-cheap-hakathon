import os, time
from contextlib import contextmanager
import httpx
from nicegui import app, ui

API = os.getenv("API_URL", "http://127.0.0.1:5001")

async def api(path, method="GET", **body):
    """Call Flask. Returns the JSON, or None after showing the error."""
    try:
        async with httpx.AsyncClient(base_url=API, timeout=15) as c:
            r = await c.request(method, path, json=body or None,
                                headers={"Authorization": app.storage.user.get("token", "")})
        if r.is_success:
            return r.json()
        if r.status_code == 401:
            app.storage.user.pop("token", None)
        ui.notify(r.json().get("error", "Request failed"), type="negative")
    except (httpx.HTTPError, ValueError):
        ui.notify("Cannot reach the server. Is backend.py running?", type="negative")

async def act(view, path, method="POST", **body):
    if await api(path, method, **body) is not None:
        ui.notify("Done", type="positive")
        view.refresh()

@contextmanager
def shell(title):
    ui.colors(primary="#5b3df5")
    ui.add_head_html('<link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@400;600&display=swap" rel="stylesheet">')
    ui.add_css("body{font-family:'Chakra Petch',sans-serif} .q-card{border-left:4px solid #5b3df5}")
    with ui.header().classes("items-center gap-4").style("background:#14112b"):
        ui.label("Arena").classes("text-2xl")
        for text, url in [("Tournaments", "/"), ("Feed", "/feed"), ("Profile", "/me"),
                          ("Moderation", "/mod"), ("Log in", "/login")]:
            ui.link(text, url).classes("text-white")
    with ui.column().classes("w-full max-w-3xl mx-auto"):
        ui.label(title).classes("text-3xl")
        yield

@ui.page("/login")
def login_page():
    with shell("Log in or sign up"):
        name = ui.input("Username").classes("w-full")
        pw = ui.input("Password (8+ characters)", password=True).classes("w-full")
        role = ui.select(["player", "hoster"], value="player", label="Role (sign up only)").classes("w-full")

        async def login():
            res = await api("/login", "POST", username=name.value, password=pw.value)
            if res:
                app.storage.user["token"] = res["token"]
                ui.navigate.to("/me")

        async def signup():
            if await api("/register", "POST", username=name.value, password=pw.value, role=role.value):
                await login()

        with ui.row():
            ui.button("Log in", on_click=login)
            ui.button("Sign up", on_click=signup).props("outline")

@ui.page("/me")
async def me_page():
    with shell("Profile"):
        @ui.refreshable
        async def view():
            u = await api("/me")
            if not u:
                ui.link("Log in first", "/login")
                return
            ui.label(f"{u['username']} ({u['role']})" + (" ✔ verified" if u["verified"] else ""))
            fields = {}
            if u["role"] == "player":
                for key, label in [("ign", "In-game name / ID"), ("rank", "Rank"),
                                   ("game_role", "In-game role"), ("team", "Team")]:
                    fields[key] = ui.input(label, value=u[key]).classes("w-full")
                fields["lft"] = ui.switch("Looking for team", value=bool(u["lft"]))
            elif u["role"] == "hoster":
                fields["org"] = ui.input("Organization name", value=u["org"]).classes("w-full")
            if fields:
                ui.button("Save profile", on_click=lambda: act(
                    view, "/me", "PUT", **{k: f.value for k, f in fields.items()}))
            ui.label("Notifications (latest 20)").classes("text-xl")
            for n in u["notes"]:
                ui.label(n["text"])
            ui.button("Refresh", on_click=view.refresh).props("flat")
        await view()

@ui.page("/")
async def home():
    with shell("Tournaments"):
        @ui.refreshable
        async def view():
            u = await api("/me") if app.storage.user.get("token") else None
            if u and u["role"] == "hoster":
                with ui.expansion("Host a tournament").classes("w-full"):
                    f = {k: ui.input(label).classes("w-full") for k, label in
                         [("title", "Title"), ("game", "Game"), ("prize", "Prize pool"), ("start", "Start date")]}
                    f["start"].props("type=date stack-label")
                    f["format"] = ui.select({"single": "Single elimination", "double": "Double elimination",
                                             "round_robin": "Round robin"}, value="single", label="Format")
                    f["slots"] = ui.number("Max slots", value=8, min=2, max=128, precision=0)
                    ui.button("Create tournament", on_click=lambda: act(
                        view, "/tournaments", **{k: x.value for k, x in f.items()}))
            rows = await api("/tournaments") or []
            if not rows:
                ui.label("No tournaments yet. Hosts can create the first one.")
            for t in rows:
                with ui.card().classes("w-full"):
                    ui.link(t["title"], f"/t/{t['id']}").classes("text-xl")
                    ui.label(f"{t['game']}, {t['format'].replace('_', ' ')}, starts {t['start']}")
                    ui.label(f"Prize: {t['prize'] or 'none'}. Slots: {t['taken']}/{t['slots']}. "
                             f"Host: {t['org'] or 'unnamed'}{' ✔' if t['verified'] else ''}")
        await view()

@ui.page("/t/{tid}")
async def tournament_page(tid: int):
    with shell("Bracket and check-in"):
        @ui.refreshable
        async def view():
            u = await api("/me") if app.storage.user.get("token") else None
            t = await api(f"/tournaments/{tid}")
            if not t:
                return
            names = {r["id"]: r["name"] for r in t["regs"]}
            mine = {r["id"] for r in t["regs"] if u and r["user_id"] == u["id"]}
            official = u and (u["role"] == "admin" or u["id"] == t["host"])
            ui.label(t["title"]).classes("text-2xl")
            ui.label("Entrants: " + (", ".join(names.values()) or "none yet"))
            if u and u["role"] == "player" and t["open"] and not mine:
                team = ui.input("Team name (captains only, blank for solo)").classes("w-full")
                ui.button("Register", on_click=lambda: act(view, f"/tournaments/{tid}/join", team=team.value))
            if official:
                mins = ui.number("Check-in window (minutes)", value=15, min=1, precision=0)
                ui.button("Start next round", on_click=lambda: act(
                    view, f"/tournaments/{tid}/next_round", minutes=mins.value))
            for m in t["matches"]:
                with ui.card().classes("w-full"):
                    a, b = names.get(m["a"], "removed"), names.get(m["b"], "bye")
                    score = f" {m['sa']} to {m['sb']}" if m["sa"] is not None else ""
                    ui.label(f"Round {m['round']}: {a} vs {b}{score} ({m['status']})")
                    if not m["b"] or m["status"] == "confirmed":
                        continue
                    url = f"/matches/{m['id']}"
                    if m["until"]:
                        left = max(0, int((m["until"] - time.time()) / 60))
                        ui.label(f"Checked in: {a} {'yes' if m['ca'] else 'no'}, {b} "
                                 f"{'yes' if m['cb'] else 'no'}. {left} min left")
                    playing = mine & {m["a"], m["b"]}
                    if playing:
                        ui.button("Check in", on_click=lambda url=url: act(view, url + "/checkin"))
                    if playing or official:
                        with ui.row().classes("items-center"):
                            sa = ui.number(a, min=0, precision=0)
                            sb = ui.number(b, min=0, precision=0)
                            if playing:
                                ui.button("Report score", on_click=lambda url=url, sa=sa, sb=sb: act(
                                    view, url + "/report", sa=sa.value or 0, sb=sb.value or 0))
                            if official:
                                ui.button("Set final score", on_click=lambda url=url, sa=sa, sb=sb: act(
                                    view, url + "/confirm", sa=sa.value or 0, sb=sb.value or 0)).props("outline")
                                if m["status"] == "reported":
                                    ui.button("Confirm report", on_click=lambda url=url: act(view, url + "/confirm"))
            ui.button("Refresh", on_click=view.refresh).props("flat")
        await view()

@ui.page("/feed")
async def feed():
    with shell("Community feed"):
        @ui.refreshable
        async def view():
            tag = ui.select(["LFT", "LFP", "Scrim", "Highlight", "Announcement"], value="LFT", label="Tag")
            body = ui.textarea("What’s happening?").classes("w-full")
            ui.button("Post", on_click=lambda: act(view, "/posts", tag=tag.value, body=body.value))
            for p in await api("/posts") or []:
                url = f"/posts/{p['id']}"
                with ui.card().classes("w-full"):
                    with ui.row():
                        ui.badge(p["tag"])
                        ui.label(p["username"])
                    ui.label(p["body"]).classes("whitespace-pre-wrap")
                    for c in p["comments"]:
                        ui.label(f"{c['username']}: {c['body']}").classes("ml-4 text-sm")
                    reply = ui.input("Comment").classes("w-full")
                    with ui.row():
                        ui.button("Send", on_click=lambda url=url, r=reply: act(view, url + "/comment", body=r.value))
                        ui.button(f"Like ({p['likes']})", on_click=lambda url=url: act(view, url + "/like")).props("flat")
                        ui.button("Report", on_click=lambda url=url: act(view, url + "/report")).props("flat")
        await view()

@ui.page("/mod")
async def mod_page():
    with shell("Moderation"):
        @ui.refreshable
        async def view():
            d = await api("/mod")
            u = await api("/me") if d else None
            if not u:
                ui.label("Only hosts and admins can use this page.")
                return
            for x in d["users"]:
                with ui.row().classes("items-center"):
                    ui.label(x["username"] + (" (banned)" if x["banned"] else ""))
                    url = f"/mod/{x['id']}"
                    ui.button("Unban" if x["banned"] else "Ban", on_click=lambda url=url: act(view, url + "/ban"))
                    if u["role"] == "admin" and x["role"] == "hoster":
                        ui.button("Unverify" if x["verified"] else "Verify",
                                  on_click=lambda url=url: act(view, url + "/verify"))
            for r in d["reports"]:
                ui.label(f"Reported post by user #{r['user_id']}: {r['body']}")
        await view()

ui.run(title="Arena", port=8080, storage_secret=os.getenv("STORAGE_SECRET", "dev-only-change-me"))

