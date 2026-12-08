<p align="center">
  <img src="logo.png" alt="Cellular-Enabled Wireless Hotspot System" width="480">
</p>

# Cellular-Enabled Wireless Hotspot System

Captive-portal authentication and session management for a **Windows-hosted** Wi-Fi hotspot. The
hotspot shares one cellular (USB 4G/LTE) connection with many clients, requires a login before
granting internet access, records every session for accountability, and gives administrators a web
dashboard and a Flutter mobile app.

It uses Windows-native equivalents of the usual Linux hotspot stack:

| Typical Linux stack | This system |
|---|---|
| `dnsmasq` (DHCP + DNS) | Windows Internet Connection Sharing (ICS) + a custom Python DNS server |
| `iptables` | Windows Firewall rules scripted per client through PowerShell |
| `hostapd` | Windows Mobile Hotspot, or a router in AP/bridge mode |
| DHCP lease inspection | ARP table cross-referencing (`arp -a`) |

## How it works

1. **Cellular uplink**: the USB dongle appears as a normal Windows adapter. `cellular/` monitors
   connectivity and recovers the link when it drops.
2. **ICS** shares the uplink to the LAN/Wi-Fi adapter. The host becomes `192.168.137.1` and clients
   are leased addresses in `192.168.137.0/24`.
3. **DNS interception** (`dns/`): unauthenticated clients get the portal IP for every query, so any
   site they open lands on the login page. Queries from authenticated clients are forwarded upstream.
4. **Windows Firewall** (`network/`) blocks outbound traffic from unauthenticated clients. Each client
   gets an *allow* rule at login, which is removed when its session ends.
5. **Captive portal** (Flask) checks credentials against a SQLite user store with Werkzeug password
   hashes and starts a tracked session.
6. **Session manager** enforces idle and maximum-duration limits and uses the ARP table to detect
   clients that have left the network.
7. **Audit logging** (`logging_/`) records login attempts, session start/end and system events such as
   cellular drops and ICS restarts.

## Features

- Captive portal login / connected / logout pages
- Admin dashboard (`/admin/`): active sessions with revoke, user management (create, enable/disable,
  delete), logs, and analytics
- Analytics computed from stored data: session/login/new-user trends, activity by hour, a
  day × hour heatmap, session-duration distribution, peak concurrency, session end reasons, most active
  users, and repeated failed-login targets. Charts are server-rendered CSS/SVG.
- JSON API (`/api/...`) used by the mobile app: `login`, `me`, `stats`, `sessions`,
  `sessions/<id>/revoke`, `users` (list/create/toggle/delete), `logs`, `analytics`
- Inline-SVG icon set (`app/icons.py`) so the portal renders without internet access
- Flutter admin app (Android/Windows/Web), restricted to admin accounts
- Optional ESP8266 range-extender firmware

## Technology stack

- **Backend**: Python 3, Flask, Werkzeug, waitress, PyYAML, dnslib, requests; SQLite
- **Platform integration**: Windows ICS, Windows Firewall and ARP through PowerShell
- **Mobile**: Flutter
- **Firmware (optional)**: ESP8266 Arduino core

## Project structure

```
cellular-wireless-hotspot-system/
├── hotspot-auth-system/
│   ├── main.py            Entry point: full network orchestration, or --skip-network for UI-only development
│   ├── manage.py          User administration CLI
│   ├── settings.py        Loads config/config.yaml; generates data/.secret_key on first run
│   ├── db.py              SQLite access
│   ├── app/               Flask app: portal/, dashboard/, api/, auth/, session/, templates, static CSS, icons.py
│   ├── cellular/          Cellular uplink monitor + recovery
│   ├── network/           ICS manager, firewall manager, PowerShell helper
│   ├── dns/               Auth-aware DNS interceptor
│   ├── logging_/          Audit trail + dashboard metrics
│   ├── config/config.yaml Adapter names, DNS, session limits, Flask host/port, data paths
│   ├── data/              hotspot.db, logs/, .secret_key (runtime data)
│   ├── firmware/esp8266_ap_bridge/  Optional ESP8266 AP extender (see its README)
│   └── mobile/            Flutter admin app
├── docs/
│   ├── system-blueprint.md   Architecture blueprint
│   └── system-guide.pdf      Illustrated system guide
└── logo.png
```

## Installation

```bash
cd hotspot-auth-system
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt      # Windows
# .venv/bin/python -m pip install -r requirements.txt         # Linux/macOS (UI development only)
```

Create the first administrator:

```bash
.venv\Scripts\python manage.py create-admin <username> --password <password>
```

Other commands: `add-user`, `list-users`, `disable-user <id>`, `enable-user <id>`, `delete-user <id>`.
If you omit `--password`, you are prompted for it.

## Configuration

Edit `hotspot-auth-system/config/config.yaml`:

| Key | Meaning |
|---|---|
| `cellular.adapter_name`, `network.cellular_adapter_name` | Name of the USB modem adapter |
| `network.lan_adapter_name` | Adapter that receives the shared connection (the Mobile Hotspot adapter) |
| `network.portal_ip`, `dns.bind_ip` | ICS host address (default `192.168.137.1`) |
| `dns.upstream` | Upstream resolver for authenticated clients |
| `session.idle_timeout_minutes`, `session.max_session_hours`, `session.arp_check_interval_seconds` | Session policy |
| `flask.host`, `flask.port` | Portal bind address (default `0.0.0.0:80`) |
| `flask.secret_key` | Leave empty to auto-generate `data/.secret_key` |

## Running

**UI development** (no admin rights or hardware needed; ICS, firewall, DNS and cellular are skipped):

```bash
.venv\Scripts\python main.py --skip-network --dev-server --host 127.0.0.1 --port 8080
```

The portal is at `http://127.0.0.1:8080/` and the admin dashboard at `http://127.0.0.1:8080/admin/`.

**Real deployment** (Windows, run as **Administrator**). This configures ICS, applies the default-block
firewall rules, starts the DNS interceptor and serves the app with waitress:

```bash
.venv\Scripts\python main.py
```

**Mobile admin app**:

```bash
cd hotspot-auth-system/mobile
flutter pub get
flutter run            # or: flutter build apk --debug
```

On the login screen, set **Server address** to the backend (`http://192.168.137.1` in a deployment, or
`http://127.0.0.1:8080` for a dev instance) and sign in with an admin account.

## Known limitations

- The firewall model depends on a per-client allow rule taking precedence over the blanket block rule.
  This has not been proven on real hardware. The documented fallback is to move the portal/firewall layer
  to an OpenWrt router running `nodogsplash` and keep this backend unchanged.
- Clients are identified by IP address. MAC addresses are recorded from ARP for auditing only.
- Data-usage metering is approximate.
- The ESP8266 extender NATs traffic, so every device behind it appears to the backend as one client.
- There are no automated backend tests. The Flutter app has a widget test only.
- Out of scope: multi-site management, billing, enterprise redundancy.
