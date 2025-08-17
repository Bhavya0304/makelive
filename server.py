#!/usr/bin/env python3
"""
Simple port allocation server for reverse SSH tunnels.

API:
  POST /allocate   -> {port, url}
  POST /heartbeat  -> {status}
  POST /release    -> {status}
  GET  /ports      -> allocations (debug)

Auth: Bearer token via AUTH_TOKEN.
Config: .env (see .env.server.example).
"""
import os
import time
import socket
import threading
from typing import Dict, Any
from flask import Flask, request, jsonify

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

app = Flask(__name__)

DOMAIN = os.getenv("TUNNEL_DOMAIN", "example.com")
SCHEME = os.getenv("TUNNEL_SCHEME", "http")
PORT_START = int(os.getenv("PORT_START", "20000"))
PORT_END = int(os.getenv("PORT_END", "21000"))
AUTH_TOKEN = os.getenv("AUTH_TOKEN", "changeme")
HEARTBEAT_TTL = int(os.getenv("HEARTBEAT_TTL", "45"))
SERVER_BIND = os.getenv("SERVER_BIND", "0.0.0.0")
SERVER_PORT = int(os.getenv("SERVER_PORT", "5001"))

allocations: Dict[int, Dict[str, Any]] = {}
lock = threading.Lock()

def _authorized(req) -> bool:
    return req.headers.get("Authorization", "") == f"Bearer {AUTH_TOKEN}"

def is_port_free(port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        try: s.close()
        except Exception: pass

def allocate_free_port(client_id: str) -> int:
    for p in range(PORT_START, PORT_END + 1):
        if p in allocations:
            continue
        if is_port_free(p):
            allocations[p] = {"client_id": client_id, "last": time.time()}
            return p
    return -1

def gc_thread():
    while True:
        time.sleep(10)
        now = time.time()
        with lock:
            expired = [p for p, meta in allocations.items() if now - meta.get("last", 0) > HEARTBEAT_TTL]
            for p in expired:
                allocations.pop(p, None)

@app.route("/allocate", methods=["POST"])
def route_allocate():
    if not _authorized(request):
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    client_id = data.get("client_id", "unknown")
    with lock:
        port = allocate_free_port(client_id)
    if port < 0:
        return jsonify({"error": "no_free_port"}), 503
    url = f"{SCHEME}://{DOMAIN}:{port}"
    return jsonify({"port": port, "url": url})

@app.route("/heartbeat", methods=["POST"])
def route_heartbeat():
    if not _authorized(request):
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    port = int(data.get("port", -1))
    client_id = data.get("client_id")
    with lock:
        meta = allocations.get(port)
        if not meta:
            return jsonify({"status": "unknown_allocation"}), 404
        if meta.get("client_id") != client_id:
            return jsonify({"status": "client_mismatch"}), 403
        meta["last"] = time.time()
    return jsonify({"status": "ok"})

@app.route("/release", methods=["POST"])
def route_release():
    if not _authorized(request):
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    port = int(data.get("port", -1))
    client_id = data.get("client_id")
    with lock:
        meta = allocations.get(port)
        if not meta:
            return jsonify({"status": "not_allocated"}), 200
        if meta.get("client_id") and client_id and meta["client_id"] != client_id:
            return jsonify({"status": "client_mismatch"}), 403
        allocations.pop(port, None)
    return jsonify({"status": "released"})

@app.route("/ports", methods=["GET"])
def route_ports():
    if not _authorized(request):
        return jsonify({"error": "unauthorized"}), 401
    with lock:
        data = {str(p): {"client_id": m.get("client_id"), "last": m.get("last")} for p, m in allocations.items()}
    return jsonify({"allocations": data, "range": [PORT_START, PORT_END], "domain": DOMAIN})

@app.get("/health")
def health():
    return {"ok": True, "domain": DOMAIN, "range": [PORT_START, PORT_END]}

if __name__ == "__main__":
    threading.Thread(target=gc_thread, daemon=True).start()
    print(f"[server] {SERVER_BIND}:{SERVER_PORT} — domain={DOMAIN}, range={PORT_START}-{PORT_END}")
    app.run(host=SERVER_BIND, port=SERVER_PORT)
