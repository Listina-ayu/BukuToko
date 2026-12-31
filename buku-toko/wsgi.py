"""Titik masuk produksi: aplikasi dengan login. Jangan jalankan app.py di server."""
import hmac
import os
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from flask import jsonify, redirect, render_template_string, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

from app import BukuTokoApp

PASSWORD = os.environ.get("BUKUTOKO_PASSWORD", "")
SECRET = os.environ.get("BUKUTOKO_SECRET_KEY", "")
if len(PASSWORD) < 10 or len(SECRET) < 32:
    raise RuntimeError("Isi BUKUTOKO_PASSWORD (min. 10) dan BUKUTOKO_SECRET_KEY (min. 32 karakter).")

BASE = Path(__file__).resolve().parent
app = BukuTokoApp(str(BASE / "database" / "bukutoko.db")).app
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.config.update(
    SECRET_KEY=SECRET,
    SESSION_COOKIE_SECURE=os.environ.get("BUKUTOKO_COOKIE_SECURE", "1") == "1",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)

PAGE = """<!doctype html><html lang="id"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Masuk BukuToko</title>
<style>body{font-family:sans-serif;max-width:320px;margin:15vh auto;padding:0 20px}
input,button{box-sizing:border-box;width:100%;padding:12px;margin-top:10px;font-size:16px}</style>
<h2>BukuToko</h2><p>{{ pesan }}</p>
<form method="post"><input type="password" name="password" placeholder="Kata sandi" required autofocus>
<button>Masuk</button></form></html>"""

gagal = {}  # ip -> waktu percobaan gagal (disimpan di memori)


@app.before_request
def lindungi():
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.host:
            return jsonify(status="error", message="Permintaan ditolak."), 403
    if request.endpoint == "login" or session.get("masuk"):
        return None
    if request.path.startswith("/api/"):
        return jsonify(status="error", message="Silakan masuk kembali."), 401
    return redirect("/login")


@app.route("/login", methods=["GET", "POST"])
def login():
    pesan, kode = "", 200
    if request.method == "POST":
        ip, now = request.remote_addr, time.time()
        riwayat = [t for t in gagal.get(ip, []) if now - t < 900]
        if len(riwayat) >= 5:
            pesan, kode = "Terlalu banyak percobaan. Coba lagi 15 menit lagi.", 429
        elif hmac.compare_digest(request.form.get("password", "").encode(), PASSWORD.encode()):
            gagal.pop(ip, None)
            session.clear()
            session.permanent = True
            session["masuk"] = True
            return redirect("/")
        else:
            gagal[ip] = riwayat + [now]
            pesan, kode = "Kata sandi salah.", 401
    return render_template_string(PAGE, pesan=pesan), kode


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect("/login")


@app.after_request
def tanpa_cache(response):
    if not request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response
