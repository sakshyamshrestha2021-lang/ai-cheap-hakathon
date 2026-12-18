import secrets
import sqlite3
from flask import Flask, abort, g, jsonify, request, send_file, session
from werkzeug.security import check_password_hash, generate_password_hash  # installed with Flask

app = Flask(__name__)
app.config.update(SECRET_KEY="dev-only-change-me", SESSION_COOKIE_SAMESITE="Strict")
app.config.from_prefixed_env()  # FLASK_SECRET_KEY, FLASK_ADMIN
DB = "arena.db"
SCHEMA = """
create table if not exists users(id integer primary key, username text unique collate nocase, pw text,
 role text, ign text default '', rank text default '', game_role text default '', team text default '',
 lft int default 0, org text default '', verified int default 0, banned int default 0);
create table if not exists tournaments(id integer primary key, host int, title text, game text, format text,
 prize text, slots int, start text, open int default 1);
create table if not exists regs(id integer primary key, tid int, user_id int, name text collate nocase,
 unique(tid,user_id), unique(tid,name));
create table if not exists matches(id integer primary key, tid int, round int, a int, b int, sa int, sb int,
 winner int, status text default 'pending', until real, ca int default 0, cb int default 0);
create table if not exists posts(id integer primary key, user_id int, tag text, body text, at real);
create table if not exists comments(id integer primary key, post int, user_id int, body text);
create table if not exists likes(post int, user_id int, unique(post,user_id));
create table if not exists notes(id integer primary key, user_id int, text text, seen int default 0);
create table if not exists reports(id integer primary key, post int, by_id int, reason text);
create table if not exists bans(host int, user_id int, unique(host,user_id));
"""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB, isolation_level=None, timeout=10)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.db.close()  # an unfinished transaction rolls back

def q(sql, *args):
    return [dict(r) for r in db().execute(sql, args).fetchall()]

def one(sql, *args):
    rows = q(sql, *args)
    return rows[0] if rows else None

def need(ok, msg, code=400):
    if not ok:
        abort(code, msg)

@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
def err(e):
    return jsonify(error=e.description), e.code

def data():
    return request.get_json(silent=True) or {}

def user(*roles):
    u = one("select * from users where id=?", session.get("uid"))
    need(u and not u["banned"], "Please log in", 401)
    need(not roles or u["role"] in roles, "Not allowed for your role", 403)
    return u

def now():
    return int(one("select strftime('%s','now') t")["t"])

def notify(uid, text):
    q("insert into notes(user_id,text) values(?,?)", uid, text)

@app.get("/")
def index():
    return send_file("index.html")

@app.post("/register")
def register():
    d = data()
    name, pw = d.get("username", "").strip(), d.get("password", "")
    need(name and len(pw) >= 8, "Username and 8+ character password required")
    need(d.get("role") in ("player", "hoster"), "Pick player or hoster")
    try:
        q("insert into users(username,pw,role) values(?,?,?)", name,
          generate_password_hash(pw, method="pbkdf2"), d["role"])
    except sqlite3.IntegrityError:
        need(False, "Username taken")
    return jsonify(ok=True)

@app.post("/enter")
def enter():
    """Passwordless entry for demos: pick a name and role; the account is created on first use."""
    d = data()
    name = d.get("username", "").strip()[:30]
    need(name, "Pick a name")
    u = one("select * from users where username=?", name)
    if not u:
        need(d.get("role") in ("player", "hoster"), "Pick player or hoster")
        q("insert into users(username,pw,role) values(?,?,?)", name,
          generate_password_hash(secrets.token_hex(8), method="pbkdf2"), d["role"])
        u = one("select * from users where username=?", name)
    need(u["role"] != "admin" and not u["banned"], "That name isn't available", 403)
    session.clear()
    session["uid"] = u["id"]
    return jsonify(ok=True)

@app.post("/login")
def login():
    d = data()
    u = one("select * from users where username=?", d.get("username", ""))
    ok = u and check_password_hash(u["pw"], d.get("password", ""))
    need(ok and not u["banned"], "Wrong login or account banned", 401)
    session.clear()
    session["uid"] = u["id"]
    return jsonify(ok=True)

@app.route("/me", methods=["GET", "PUT"])
def me():
    u = user()
    if request.method == "PUT":
        allowed = {"player": ("ign", "rank", "game_role", "team", "lft"), "hoster": ("org",)}.get(u["role"], ())
        for k, v in data().items():
            if k in allowed:
                q(f"update users set {k}=? where id=?", v, u["id"])
        u = user()
    u.pop("pw")
    u["notes"] = q("select * from notes where user_id=? order by id desc limit 20", u["id"])
    return jsonify(u)

@app.get("/tournaments")
def tournaments():
    return jsonify(q("""select t.*, u.org, u.verified, (select count(*) from regs where tid=t.id) taken
        from tournaments t join users u on u.id=t.host order by start"""))

@app.post("/tournaments")
def create():
    u, d = user("hoster"), data()
    need(all(d.get(k) for k in ("title", "game", "start")), "Title, game and date required")
    need(d.get("format") in ("single", "double", "round_robin"), "Bad format")
    need(2 <= int(d.get("slots") or 0) <= 128, "Slots must be 2 to 128")
    q("insert into tournaments(host,title,game,format,prize,slots,start) values(?,?,?,?,?,?,?)", u["id"],
      d["title"], d["game"], d["format"], d.get("prize", ""), int(d["slots"]), d["start"])
    for p in q("select id from users where role='player'"):
        notify(p["id"], f"Registration open: {d['title']}")
    return jsonify(ok=True)

def tourney(tid):
    t = one("select * from tournaments where id=?", tid)
    need(t, "No such tournament", 404)
    return t

@app.get("/tournaments/<int:tid>")
def detail(tid):
    t = tourney(tid)
    t["regs"] = q("select * from regs where tid=?", tid)
    t["matches"] = q("select * from matches where tid=? order by round,id", tid)
    return jsonify(t)

@app.post("/tournaments/<int:tid>/join")
def join(tid):
    u = user("player")
    need(u["ign"], "Add your in-game name on your profile first")
    name = data().get("team", "").strip() or u["ign"]
    db().execute("begin immediate")  # stops two people taking the last slot
    t = tourney(tid)
    need(t["open"], "Registration closed")
    need(not one("select 1 from bans where host=? and user_id=?", t["host"], u["id"]), "This host banned you", 403)
    need(one("select count(*) n from regs where tid=?", tid)["n"] < t["slots"], "Tournament full")
    try:
        q("insert into regs(tid,user_id,name) values(?,?,?)", tid, u["id"], name)
    except sqlite3.IntegrityError:
        need(False, "You or that team name is already registered")
    db().commit()
    return jsonify(ok=True)

def pairings(t):
    """Next round as (a, b) pairs; b is None for a bye."""
    ids = [r["id"] for r in q("select id from regs where tid=? order by id", t["id"])]
    done = q("select * from matches where tid=?", t["id"])
    losses, byes = dict.fromkeys(ids, 0), dict.fromkeys(ids, 0)
    for m in done:
        if m["b"] is None:
            byes[m["a"]] += 1
        else:
            losses[m["b"] if m["winner"] == m["a"] else m["a"]] += 1
    limit = 2 if t["format"] == "double" else 1
    alive = [i for i in ids if losses[i] < limit]
    if len(alive) < 2:
        return []
    groups = [[i for i in alive if losses[i] == n] for n in range(limit)]
    if limit == 2 and len(alive) == 2:
        groups = [alive]  # grand final (and reset if needed)
    out = []
    for grp in groups:
        if len(grp) > 1 and len(grp) % 2:
            bye = min(grp, key=byes.get)
            grp.remove(bye)
            out.append((bye, None))
        out += list(zip(grp[::2], grp[1::2]))
    return out

def round_robin(ids):
    ids = ids + [None] if len(ids) % 2 else ids[:]
    for r in range(len(ids) - 1):
        for i in range(len(ids) // 2):
            a, b = ids[i], ids[-1 - i]
            if a and b:
                yield r + 1, a, b
        ids.insert(1, ids.pop())

def add_match(tid, rnd, a, b):
    q("insert into matches(tid,round,a,b,winner,status) values(?,?,?,?,?,?)", tid, rnd, a, b,
      a if b is None else None, "confirmed" if b is None else "pending")

@app.post("/tournaments/<int:tid>/next_round")
def next_round(tid):
    u = user("hoster", "admin")
    db().execute("begin immediate")
    t = tourney(tid)
    need(u["role"] == "admin" or t["host"] == u["id"], "Not your tournament", 403)
    ids = [r["id"] for r in q("select id from regs where tid=? order by id", tid)]
    need(len(ids) >= 2, "Need at least 2 entrants")
    pending = q("select * from matches where tid=? and status!='confirmed' order by round", tid)
    need(not any(m["until"] for m in pending), "Finish the current round first")
    if not pending:
        last = one("select max(round) r from matches where tid=?", tid)["r"] or 0
        if t["format"] == "round_robin":
            need(not last, "Tournament complete")
            for rnd, a, b in round_robin(ids):
                add_match(tid, rnd, a, b)
        else:
            pairs = pairings(t)
            need(pairs, "Tournament complete")
            for a, b in pairs:
                add_match(tid, last + 1, a, b)
        q("update tournaments set open=0 where id=?", tid)
        pending = q("select * from matches where tid=? and status!='confirmed' order by round", tid)
    until = now() + 60 * int(data().get("minutes") or 15)
    for m in pending:
        if m["round"] == pending[0]["round"]:
            q("update matches set until=? where id=?", until, m["id"])
            for r in q("select * from regs where id in (?,?)", m["a"], m["b"]):
                notify(r["user_id"], f"Match ready in {t['title']}: check in now")
    db().commit()
    return jsonify(ok=True)

@app.post("/matches/<int:mid>/<action>")
def match_action(mid, action):
    u, d = user(), data()
    m = one("select * from matches where id=?", mid)
    need(m and m["b"] and m["status"] != "confirmed", "Match not available")
    t = tourney(m["tid"])
    official = u["role"] == "admin" or t["host"] == u["id"]
    mine = one("select id from regs where id in (?,?) and user_id=?", m["a"], m["b"], u["id"])
    if action == "checkin":
        need(mine and m["until"] and now() < m["until"], "Check-in is not open for you")
        q(f"update matches set {'ca' if mine['id'] == m['a'] else 'cb'}=1 where id=?", mid)
    elif action == "report":
        need(mine and m["ca" if mine["id"] == m["a"] else "cb"], "Check in first")
        sa, sb = int(d["sa"]), int(d["sb"])
        need(sa >= 0 and sb >= 0 and sa != sb, "Scores must differ")
        q("update matches set sa=?,sb=?,winner=?,status='reported' where id=?",
          sa, sb, m["a"] if sa > sb else m["b"], mid)
        notify(t["host"], f"Score awaiting confirmation in {t['title']}")
    elif action == "confirm":
        need(official, "Only the host or an admin can confirm", 403)
        if "sa" in d:  # host override, e.g. a no-show forfeit
            sa, sb = int(d["sa"]), int(d["sb"])
            need(m["until"] and sa != sb, "Round must be open and scores differ")
            q("update matches set sa=?,sb=?,winner=? where id=?", sa, sb, m["a"] if sa > sb else m["b"], mid)
        else:
            need(m["status"] == "reported", "Nothing to confirm")
        q("update matches set status='confirmed' where id=?", mid)
    else:
        abort(404)
    return jsonify(ok=True)

@app.route("/posts", methods=["GET", "POST"])
def posts():
    if request.method == "POST":
        u, d = user(), data()
        need(d.get("tag") in ("LFT", "LFP", "Scrim", "Highlight", "Announcement") and d.get("body", "").strip(),
             "Tag and text required")
        q("insert into posts(user_id,tag,body,at) values(?,?,?,?)", u["id"], d["tag"], d["body"][:2000], now())
    rows = q("""select p.*, u.username, (select count(*) from likes where post=p.id) likes
        from posts p join users u on u.id=p.user_id where not u.banned order by at desc limit 50""")
    for p in rows:
        p["comments"] = q("select c.body,u.username from comments c join users u on u.id=c.user_id "
                          "where post=? and not u.banned", p["id"])
    return jsonify(rows)

@app.post("/posts/<int:pid>/<action>")
def post_action(pid, action):
    u, d = user(), data()
    p = one("select * from posts where id=?", pid)
    need(p, "No such post", 404)
    if action == "like":
        if not db().execute("delete from likes where post=? and user_id=?", (pid, u["id"])).rowcount:
            q("insert into likes values(?,?)", pid, u["id"])
    elif action == "comment":
        need(d.get("body", "").strip(), "Write something first")
        q("insert into comments(post,user_id,body) values(?,?,?)", pid, u["id"], d["body"][:500])
        if p["user_id"] != u["id"]:
            notify(p["user_id"], f"{u['username']} replied to your post")
    elif action == "report":
        q("insert into reports(post,by_id,reason) values(?,?,?)", pid, u["id"], d.get("reason", ""))
    else:
        abort(404)
    return jsonify(ok=True)

@app.get("/mod")
def mod():
    u = user("admin", "hoster")
    if u["role"] == "admin":
        return jsonify(users=q("select id,username,role,banned,verified from users where role!='admin'"),
                       reports=q("select r.reason,p.body,p.user_id from reports r join posts p on p.id=r.post"))
    return jsonify(users=q("""select distinct u.id,u.username,
        exists(select 1 from bans where host=? and user_id=u.id) banned
        from regs r join users u on u.id=r.user_id join tournaments t on t.id=r.tid where t.host=?""",
        u["id"], u["id"]), reports=[])

@app.post("/mod/<int:uid>/<action>")
def mod_action(uid, action):
    u = user("admin", "hoster")
    if u["role"] == "admin" and action in ("ban", "verify"):
        col = "banned" if action == "ban" else "verified"
        q(f"update users set {col}=1-{col} where id=? and role!='admin'", uid)
    elif u["role"] == "hoster" and action == "ban":
        if not db().execute("delete from bans where host=? and user_id=?", (u["id"], uid)).rowcount:
            q("insert into bans values(?,?)", u["id"], uid)
            q("delete from regs where user_id=? and tid in (select id from tournaments where host=? and open=1)",
              uid, u["id"])
    else:
        abort(403)
    return jsonify(ok=True)

with sqlite3.connect(DB) as con:
    con.executescript(SCHEMA)
    con.execute("update users set role='admin' where username=?", (str(app.config.get("ADMIN", "")),))

if __name__ == "__main__":
    app.run(port=5001)
