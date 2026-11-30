#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exos - serveur web de suivi d'exercices physiques (multi-parties du corps).

Config : ~/.hermes/exos/exercices.json
Journal: ~/.hermes/exos/log/YYYY-MM-DD.json
App HTML: ~/.hermes/scripts/exos-app.html
"""
import json
import os
import re
import hmac
import shutil
import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
EXOS_DIR = os.environ.get("EXOS_DIR", os.path.expanduser("~/.hermes/exos"))
LOG_DIR = os.path.join(EXOS_DIR, "log")
CONFIG = os.path.join(EXOS_DIR, "exercices.json")
APP_HTML = os.path.join(HERE, "exos-app.html")
STATIC_DIR = os.environ.get("EXOS_STATIC_DIR", os.path.expanduser("~/.hermes/exos-static"))
PORT = int(os.environ.get("EXOS_PORT", "8083"))
COOKIE = "exos_session"


def load_env():
    """Charge ~/.hermes/.env si la variable n'est pas deja dans l'environnement."""
    path = os.path.expanduser("~/.hermes/.env")
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    except OSError:
        pass


load_env()
TOKEN = os.environ.get("EXOS_TOKEN", "")


def today_str():
    return datetime.datetime.now().strftime("%Y-%m-%d")


def load_config():
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)


def load_log(date):
    p = os.path.join(LOG_DIR, date + ".json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    return {"date": date, "faits": {}}


def save_log(date, log):
    os.makedirs(LOG_DIR, exist_ok=True)
    p = os.path.join(LOG_DIR, date + ".json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def load_full_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"version": 1, "exercices": []}


def save_config(cfg):
    """Valide et ecrit exercices.json. Retourne None si OK, sinon un message d'erreur."""
    if not isinstance(cfg, dict) or not isinstance(cfg.get("exercices"), list):
        return "structure invalide"
    lieux = ("travail", "maison")
    seen = set()
    out = []
    for i, ex in enumerate(cfg["exercices"]):
        if not isinstance(ex, dict):
            return "exercice %d invalide" % (i + 1)
        nom = str(ex.get("nom", "")).strip()
        if not nom:
            return "exercice %d sans nom" % (i + 1)
        eid = str(ex.get("id", "")).strip()
        if not eid:
            import unicodedata
            base = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
            eid = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or ("exo-%d" % (i + 1))
        while eid in seen:
            eid = eid + "-x"
        seen.add(eid)
        lieu = ex.get("lieu") if ex.get("lieu") in lieux else "travail"
        jours = ex.get("jours")
        if isinstance(jours, list):
            clean = sorted({int(j) for j in jours if str(j).strip().isdigit() and 1 <= int(j) <= 7})
            jours = clean if clean else None
        else:
            jours = None
        try:
            freq = int(ex.get("frequence", 1))
        except (ValueError, TypeError):
            freq = 1
        if freq < 1:
            freq = 1
        fenetre = str(ex.get("fenetre", "")).strip()
        if not fenetre:
            fenetre = "08:00-17:00" if lieu == "travail" else "18:00-23:00"
        out.append({
            "id": eid,
            "nom": nom,
            "partie": str(ex.get("partie", "")).strip(),
            "lieu": lieu,
            "fenetre": fenetre,
            "jours": jours,
            "frequence": freq,
            "duree": str(ex.get("duree", "")).strip(),
            "consigne": str(ex.get("consigne", "")).strip(),
            "animation": (str(ex.get("animation")).strip() or None) if ex.get("animation") else None,
            "actif": bool(ex.get("actif", True)),
        })
    try:
        if os.path.exists(CONFIG):
            shutil.copy2(CONFIG, CONFIG + ".bak")
    except OSError:
        pass
    new = {
        "version": cfg.get("version", 1),
        "auteur": cfg.get("auteur", "Alexis"),
        "note": cfg.get("note", ""),
        "exercices": out,
    }
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CONFIG)
    return None


def weekday_of(date_str):
    y, m, d = (int(x) for x in date_str.split("-"))
    return datetime.date(y, m, d).weekday() + 1  # 1=lundi .. 7=dimanche


def scheduled(ex, dow):
    jours = ex.get("jours")
    return jours is None or dow in jours


def cible_of(ex):
    return int(ex.get("frequence", 1) or 1)


def faits_of(log, ex_id):
    v = log.get("faits", {}).get(ex_id, [])
    return v if isinstance(v, list) else []


def build_exercices_for(date_str):
    cfg = load_config()
    log = load_log(date_str)
    dow = weekday_of(date_str)
    out = []
    for ex in cfg.get("exercices", []):
        if ex.get("actif") is False or not scheduled(ex, dow):
            continue
        item = dict(ex)
        item["cible"] = cible_of(ex)
        item["fait"] = len(faits_of(log, ex.get("id")))
        out.append(item)
    return out


def build_data():
    d = today_str()
    exercices = build_exercices_for(d)
    total = sum(e["cible"] for e in exercices)
    done = sum(min(e["fait"], e["cible"]) for e in exercices)
    return {
        "date": d,
        "exercices": exercices,
        "today": {"total": total, "done_total": done},
        "streak": compute_streak(),
        "history": history(7),
    }


def day_complete(date_str):
    exs = build_exercices_for(date_str)
    if not exs:
        return None  # rien de programme
    return all(e["fait"] >= e["cible"] for e in exs)


def compute_streak():
    today = datetime.date.today()
    streak = 0
    # aujourd'hui compte s'il est complet, sinon on part d'hier
    start = 0 if day_complete(today.isoformat()) is True else 1
    for i in range(start, 400):
        ds = (today - datetime.timedelta(days=i)).isoformat()
        if day_complete(ds) is True:
            streak += 1
        else:
            break
    return streak


def history(n):
    today = datetime.date.today()
    out = []
    for i in range(n - 1, -1, -1):
        ds = (today - datetime.timedelta(days=i)).isoformat()
        exs = build_exercices_for(ds)
        total = sum(e["cible"] for e in exs)
        done = sum(min(e["fait"], e["cible"]) for e in exs)
        out.append({
            "date": ds,
            "label": "%s %s" % (ds[8:], ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"][weekday_of(ds) - 1]),
            "total": total,
            "done": done,
        })
    return out


LOGIN_HTML = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Exos - Connexion</title>
<style>body{margin:0;background:#0f1115;color:#e8eaed;font-family:-apple-system,Segoe UI,Roboto,sans-serif;
display:flex;min-height:100vh;align-items:center;justify-content:center}
form{background:#171a21;padding:28px;border-radius:16px;width:88%;max-width:340px;border:1px solid #262a33}
h1{font-size:20px;margin:0 0 18px}input{width:100%;padding:13px;border-radius:10px;border:1px solid #333;
background:#0f1115;color:#e8eaed;font-size:16px;box-sizing:border-box}
button{width:100%;margin-top:14px;padding:13px;border:0;border-radius:10px;background:#6c5ce7;color:#fff;
font-size:16px;font-weight:600;cursor:pointer}.error{color:#e5484d;font-size:13px;margin-top:10px}
a{color:#9aa2ad;font-size:13px;text-decoration:none}</style></head><body>
<form method="post" action="/login"><h1>Exos</h1>
<input type="password" name="token" placeholder="Jeton d acces" autofocus autocomplete="current-password">
<button type="submit">Entrer</button>__ERR__</form></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # --- helpers ---
    def _authed(self):
        ck = self.headers.get("Cookie", "")
        m = re.search(r"(?:^|;\s*)" + COOKIE + r"=([^;]+)", ck)
        if not m or not TOKEN:
            return False
        return hmac.compare_digest(m.group(1), TOKEN)

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _html(self, text, code=200, cookie=None):
        b = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, must-revalidate")
        self.send_header("Content-Length", str(len(b)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(b)

    def _redir(self, loc, cookie=None):
        self.send_response(303)
        self.send_header("Location", loc)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    # --- GET ---
    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/login":
            err = '<div class="error">Jeton incorrect.</div>' if "error=1" in self.path else ""
            self._html(LOGIN_HTML.replace("__ERR__", err))
            return

        if path == "/logout":
            self._redir("/login", cookie=COOKIE + "=; Path=/; Max-Age=0")
            return

        if path.startswith("/asset/"):
            self._serve_static(path[len("/asset/"):])
            return

        if path.startswith("/api/"):
            if not self._authed():
                self._json({"error": "auth"}, 401)
                return
            if path.startswith("/api/data"):
                self._json(build_data())
                return
            if path.startswith("/api/config"):
                self._json(load_full_config())
                return
            self._json({"error": "notfound"}, 404)
            return

        # page principale : servie toujours, le JS gere le 401
        try:
            with open(APP_HTML, encoding="utf-8") as f:
                self._html(f.read())
        except OSError:
            self._html("<h1>App indisponible</h1>", 500)

    # --- POST ---
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length else b""

        if path == "/login":
            from urllib.parse import parse_qs
            params = parse_qs(raw.decode("utf-8"))
            tok = (params.get("token", [""])[0] or "").strip()
            if TOKEN and hmac.compare_digest(tok, TOKEN):
                ck = COOKIE + "=" + TOKEN + "; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax"
                self._redir("/", cookie=ck)
            else:
                self._redir("/login?error=1")
            return

        if not self._authed():
            self._json({"error": "auth"}, 401)
            return

        if path.startswith("/api/config"):
            try:
                cfg = json.loads(raw.decode("utf-8")) if raw else {}
            except ValueError:
                self._json({"error": "json invalide"}, 400)
                return
            err = save_config(cfg)
            if err:
                self._json({"error": err}, 400)
            else:
                self._json({"ok": True})
            return

        body = {}
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            pass
        ex_id = body.get("id", "")
        ex_ids = {e.get("id") for e in load_config().get("exercices", [])}
        if ex_id not in ex_ids:
            self._json({"error": "unknown"}, 400)
            return

        d = today_str()
        log = load_log(d)
        faits = log.setdefault("faits", {})
        lst = faits.get(ex_id, [])
        if not isinstance(lst, list):
            lst = []

        if path.startswith("/api/plus"):
            ex = next(e for e in load_config()["exercices"] if e.get("id") == ex_id)
            cible = cible_of(ex)
            if len(lst) < cible:
                lst.append(datetime.datetime.now().strftime("%H:%M"))
            faits[ex_id] = lst
            save_log(d, log)
            self._json({"ok": True, "fait": len(lst), "cible": cible})
            return

        if path.startswith("/api/reset"):
            faits[ex_id] = []
            save_log(d, log)
            self._json({"ok": True, "fait": 0})
            return

        self._json({"error": "notfound"}, 404)

    def _serve_static(self, name):
        name = os.path.basename(name)
        p = os.path.join(STATIC_DIR, name)
        if not os.path.isfile(p):
            self.send_error(404)
            return
        ext = name.rsplit(".", 1)[-1].lower()
        ctype = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                 "svg": "image/svg+xml", "gif": "image/gif", "webp": "image/webp",
                 "webm": "video/webm", "mp4": "video/mp4"}.get(ext, "application/octet-stream")
        with open(p, "rb") as f:
            b = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


if __name__ == "__main__":
    os.makedirs(LOG_DIR, exist_ok=True)
    print("Exos sur http://127.0.0.1:%d (jour=%s)" % (PORT, today_str()))
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
