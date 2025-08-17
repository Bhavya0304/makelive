# makelive mini-tunneler

## Server (VPS)
1) Copy `server.py`, `.env.server.example`, `requirements_server.txt` to VPS.
2) `pip install -r requirements_server.txt`
3) `cp .env.server.example .env` and edit values (domain, range, AUTH_TOKEN).
4) Run:
   - `python3 server.py`
   - or `gunicorn -w 1 -b 0.0.0.0:5001 server:app`
5) Open firewall for PORT_START..PORT_END on the VPS.
6) SSH server must allow reverse forwards publicly:
   - in `/etc/ssh/sshd_config` ensure:
     AllowTcpForwarding yes
     GatewayPorts clientspecified
   - `sudo systemctl restart ssh`

## Client
1) Copy `makelive`, `.env.client.example`, `requirements_client.txt` locally.
2) `pip install -r requirements_client.txt`
3) `cp .env.client.example .env` and edit values (server url, token, SSH host/user), Also paste and setup your private (Highly Protected Only for making reverse tunnel and no Shell access) here name it tunneluser.key.
4) `chmod +x ./makelive`
5) Run your app locally (e.g., Flask on port 8080), then:
   - `./makelive 8080`
6) Output shows your public URL like `http://<domain>:<allocated-port>`.

## Security Notes
- AUTH_TOKEN must match between client and server.
- Anyone with the token can allocate ports; keep it secret.
- For HTTPS, put a reverse proxy (Caddy/Nginx/Traefik) in front to terminate TLS and map ports.

## How it works
- Client POSTs `/allocate` → gets free port + URL.
- Client starts `ssh -R 0.0.0.0:<port>:localhost:<local_port>` to the VPS.
- Client heartbeats `/heartbeat` every 15s. Server GC drops dead allocations.
- Ctrl+C on client sends `/release` and kills the SSH tunnel.
