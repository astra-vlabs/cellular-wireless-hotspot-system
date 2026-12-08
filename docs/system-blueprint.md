# SYSTEM.md — Cellular-Enabled Wireless Hotspot System with Centralized Authentication
### (Windows-hosted deployment)

## 1. Purpose of this Document

This is a **blueprint**, not code. It describes how the system should be structured — hardware layer, network layer, captive portal/authentication layer, and session management — for a deployment where the **gateway/portal host is a Windows PC** (no Linux/Raspberry Pi available). Implementation uses **Flask** for all web-facing services (captive portal, auth service, admin dashboard).

---

## 2. System Objectives (mapped from Chapter 1)

| # | Objective | System Requirement |
|---|-----------|---------------------|
| 1 | Distribute internet from a SIM-based cellular module via a wireless access point | Windows Internet Connection Sharing (ICS) or Mobile Hotspot bridging cellular uplink to Wi-Fi |
| 2 | Centralized authentication via captive portal | Flask-based captive portal + credential verification service |
| 3 | Session-based access control (monitor, manage, enforce fair usage) | Session manager with live connection tracking + quota/time enforcement |
| 4 | Test/evaluate performance, reliability, suitability | Logging + metrics module, test harness for concurrent users |

Secondary requirements from problem statement/scope:
- No unauthorized/unverified access
- Attribution of network activity to individuals (accountability/audit trail)
- Affordable off-the-shelf components only — no enterprise controller cost
- Small-scale deployment (campus lab, small office, temporary access point), limited concurrent users
- Explicitly out of scope: multi-site management, billing integration, enterprise redundancy

---

## 3. High-Level Architecture

```
                        ┌─────────────────────────────┐
                        │   CELLULAR DATA SOURCE        │
                        │  (SIM-based modem/module,     │
                        │   e.g. USB 4G dongle)          │
                        └───────────────┬───────────────┘
                                        │ USB / Windows network adapter
                                        ▼
                        ┌─────────────────────────────┐
                        │  1. WINDOWS ICS / SHARING     │
                        │  LAYER (built-in NAT + DHCP:  │
                        │   Internet Connection Sharing │
                        │   or Mobile Hotspot)          │
                        └───────────────┬───────────────┘
                                        │
                                        ▼
                        ┌─────────────────────────────┐
                        │  2. ACCESS POINT               │
                        │  (physical router in AP/bridge │
                        │   mode over Ethernet, OR        │
                        │   Windows Mobile Hotspot Wi-Fi) │
                        └───────────────┬───────────────┘
                                        │  new client connects
                                        ▼
                        ┌─────────────────────────────┐
                        │  3. DNS INTERCEPTION LAYER    │
                        │  (local DNS resolver on the   │
                        │   Windows host, resolves all  │
                        │   queries to the portal IP     │
                        │   until client is authed)      │
                        └───────────────┬───────────────┘
                                        │
                                        ▼
                        ┌─────────────────────────────┐
                        │  4. CAPTIVE PORTAL (Flask)    │
                        │  (serves login page, blocks   │
                        │   traffic pre-auth via         │
                        │   Windows Firewall rules)      │
                        └───────────────┬───────────────┘
                                        │  credentials submitted
                                        ▼
                        ┌─────────────────────────────┐
                        │  5. AUTHENTICATION SERVICE    │
                        │  (Flask route/blueprint,      │
                        │   verifies against user store,│
                        │   issues session token)       │
                        └───────────────┬───────────────┘
                                        │  on success
                                        ▼
                        ┌─────────────────────────────┐
                        │  6. SESSION MANAGER           │
                        │  (Flask background thread/    │
                        │   scheduled job: tracks        │
                        │   sessions, enforces caps,     │
                        │   removes firewall block)      │
                        └───────────────┬───────────────┘
                                        │
                       ┌────────────────┴────────────────┐
                       ▼                                  ▼
        ┌───────────────────────┐          ┌───────────────────────┐
        │ 7. LOGGING & AUDIT     │          │ 8. ADMIN DASHBOARD     │
        │ (who, when, how long,  │          │ (Flask app: view active│
        │  data used)             │          │  users, revoke, manage │
        │                         │          │  accounts)              │
        └───────────────────────┘          └───────────────────────┘
```

---

## 4. Module Breakdown

### 4.1 Cellular Data Source — `cellular_uplink`

**Responsibility:** Provide the actual internet connection the whole system shares.

- Simplest path on Windows: a **USB 4G/LTE dongle** that installs as a standard Windows network adapter (most modern dongles auto-detect and install drivers, appearing in Network Connections like any Ethernet/Wi-Fi adapter).
- This adapter becomes the "public" side of Internet Connection Sharing (Section 4.2).
- **Reliability concern (ties to Objective 4 / research question 4):** cellular links can drop; Windows doesn't auto-recover ICS cleanly in all cases, so a small monitoring script should periodically check connectivity (e.g. ping test) and, if down, attempt to reset/re-enable the adapter and ICS via PowerShell (`Restart-NetAdapter`, ICS re-toggle).

**Config (`config.yaml`) should store:**
```yaml
cellular:
  adapter_name: "Cellular"      # name as shown in Windows Network Connections
  connectivity_check_url: "http://example.com/generate_204"
  check_interval_seconds: 30
```

---

### 4.2 Windows Internet Sharing Layer — `ics_manager`

**Responsibility:** Replaces the Linux `gateway` NAT/DHCP layer. Bridges the cellular adapter to the local network.

- Uses built-in **Internet Connection Sharing (ICS)**: enabled on the cellular adapter, shared to the LAN/Wi-Fi adapter. Windows automatically assigns the host `192.168.137.1` and hands out DHCP leases to clients in `192.168.137.0/24`.
- Alternative: **Mobile Hotspot** feature does the same thing but also handles the Wi-Fi broadcast itself (see 4.3) — simpler setup, less flexible.
- **Known limitation:** ICS's DHCP server isn't scriptable/inspectable the way `dnsmasq` is. The session manager (4.6) will need to track clients primarily via **ARP table lookups** (`Get-NetNeighbor` in PowerShell, or `arp -a`) to map IP ↔ MAC, since Windows won't expose DHCP lease events directly.
- This module should be a thin wrapper (PowerShell scripts called from Python via `subprocess`) around: enabling/checking ICS status, and reading the current ARP table for connected-client discovery.

---

### 4.3 Access Point — `access_point`

**Responsibility:** Broadcast the SSID and handle Wi-Fi association of client devices.

Two supported options — pick one for the actual build, document the tradeoff in the dissertation:

- **Option A — Windows Mobile Hotspot**: PC's own Wi-Fi adapter broadcasts the SSID directly. Simplest to set up, no extra hardware. Less reliable under load and offers no control over client isolation/QoS.
- **Option B (recommended) — standalone router in AP/bridge mode**: a cheap physical router connected via Ethernet to the Windows PC's shared adapter, configured to just broadcast Wi-Fi and forward everything to the PC (no NAT/DHCP of its own). More stable, and cleanly separates "radio hardware" from "smart logic" — matches the original module separation in this blueprint.

---

### 4.4 DNS Interception Layer — `dns_interceptor`

**Responsibility:** Make an unauthenticated client's browser land on the login page automatically (no Linux `dnsmasq` equivalent on Windows, so this must be built explicitly).

- Run a lightweight DNS server on the Windows host (e.g. Python `dnslib`/`dnslib.server`, or a tool like **Acrylic DNS Proxy**) bound to the host's LAN IP.
- Configure this DNS server as the DHCP-handed-out DNS server (set in ICS/router config) so all client DNS queries route through it.
- For unauthenticated clients: resolve **every** domain to the portal host's IP (the Windows PC itself), so any site the client tries to visit lands on the Flask captive portal.
- For authenticated clients: forward their DNS queries normally to a real upstream resolver (e.g. 1.1.1.1) — this "split" behavior is exactly what the session manager's authenticated/unauthenticated client list drives.

---

### 4.5 Captive Portal — `captive_portal` (Flask)

**Responsibility:** Serve the login page and handle the credential submission flow.

- Built as a **Flask app** (or Flask Blueprint within the larger app — see Section 5 for suggested structure).
- Because DNS interception (4.4) sends all unauthenticated traffic here, the Flask app should listen on port 80 (and ideally 443 with a self-signed cert, though HTTPS captive portals get certificate warnings — common and acceptable tradeoff for this project scope, worth noting in the dissertation's limitations).
- Route structure (conceptual, not final code):
  - `GET /` → if client already authenticated (checked against session manager's active list by source IP), redirect to a "you're connected" page; otherwise show login form.
  - `POST /login` → forward credentials to the auth service (4.6).
- On successful login: instruct the firewall layer to unblock this client's IP/MAC (see 4.5.1), register the session with the session manager.
- On failure: re-render login page with an error, log the failed attempt.

**4.5.1 Traffic blocking (pre-auth enforcement)**
- Implemented via **Windows Firewall rules scripted per-client**, using PowerShell (`New-NetFirewallRule` / `Remove-NetFirewallRule`) or `netsh advfirewall firewall`.
- Default rule: block all outbound traffic from the LAN subnet except to the Flask app's own IP/port and to the DNS interceptor.
- On successful auth: add a per-client allow rule (matched by source IP, since MAC-based Windows Firewall filtering is limited) removing that client from the blocked set.
- **This is the fiddliest part of the whole system** — test this in isolation first, before building anything else on top of it. Confirm you can programmatically block/unblock a single device's internet access and have it take effect reliably.

---

### 4.6 Authentication Service — `auth_service` (Flask)

**Responsibility:** Be the single source of truth for "is this a valid user."

- A Flask Blueprint/module, called by the captive portal's `/login` route (can live in the same Flask app as the portal, or as a separate internal service — same app is simpler for this project's scope).
- Verifies submitted credentials against a user store — simplest: a local **SQLite** table of username/password-hash (use `werkzeug.security.generate_password_hash` / `check_password_hash`, which ships with Flask's dependencies already — no extra library needed).
- Issues a session identifier on success (e.g. a signed token, or simply a server-side session record keyed by client IP+MAC), passed to the session manager.
- Basic account management (add/disable/reset user) exposed only through the admin dashboard (4.9), never to end users directly.
- **Password storage must be hashed, never plaintext** — explicit design decision to state in the dissertation methodology.

---

### 4.7 Session Manager — `session_manager`

**Responsibility:** Track every authenticated connection for its lifetime, enforce fair-usage/session policies. Direct answer to Objective 3 and research question 3.

- Maintains an active-session table (SQLite or in-memory dict, persisted periodically): `{user_id, mac_address, ip_address, session_start, last_seen, data_used, time_used}`.
- Runs as a background thread inside the Flask app (or a separate lightweight scheduled script) that periodically:
  - Cross-references the Windows ARP table (via `ics_manager`, Section 4.2) to detect if a previously-connected client has disappeared from the network.
  - Checks idle timeout (no traffic/no portal activity for X minutes) → triggers disconnect.
  - Checks session duration/data caps if configured → triggers disconnect when exceeded.
- On session end (timeout, cap reached, manual revoke from dashboard, or client leaves the network): removes the client's firewall allow-rule (back to blocked/unauthenticated state) and finalizes the log entry.
- Manual revocation exposed via the admin dashboard.

---

### 4.8 Logging & Audit — `metrics_logger`

**Responsibility:** Persist everything needed for Objective 4 (testing/evaluation) and the accountability requirement in the problem statement.

- Per-session record: who, MAC/IP, start/end time, duration, data consumed (approximate — precise per-client data metering is hard without dedicated hardware; note this as a limitation), disconnect reason.
- Failed login attempts (security-relevant).
- System-level events: cellular link drops/reconnects (from 4.1's monitor), ICS restarts.
- Stored in SQLite for easy querying when writing the evaluation chapter — average session length, peak concurrent users, usage patterns, comparison against the "unmanaged/informal sharing" baseline described in the background.

---

### 4.9 Admin Dashboard — `dashboard` (Flask, optional but recommended)

**Responsibility:** Human-facing control and visibility layer.

- A separate Flask Blueprint/app (can be merged into the same Flask project, mounted under `/admin`, protected by its own admin login — distinct from regular user auth).
- View active sessions in real time (who's connected, how long, data used).
- Force-disconnect a session (calls into `session_manager`'s revoke function).
- Add/remove/disable user accounts (calls into `auth_service`).
- View historical logs/reports — feeds directly into the dissertation's evaluation chapter.
- Should bind only to the local network / localhost, never exposed to cellular WAN side.

---

## 5. Suggested Project Structure (blueprint only)

```
hotspot-auth-system/
├── config/
│   └── config.yaml
├── cellular/
│   └── cellular_uplink.py        # adapter monitoring, reconnect logic
├── network/
│   ├── ics_manager.py            # PowerShell wrapper: ICS status, ARP table reads
│   └── firewall_manager.py       # PowerShell wrapper: per-client block/allow rules
├── dns/
│   └── dns_interceptor.py        # DNS server, split resolve logic
├── app/                           # single Flask application
│   ├── __init__.py                # Flask app factory
│   ├── portal/
│   │   └── routes.py              # captive portal blueprint (/, /login)
│   ├── auth/
│   │   └── service.py             # credential verification, user store
│   ├── session/
│   │   └── manager.py             # session tracking, background timeout thread
│   ├── dashboard/
│   │   └── routes.py              # admin blueprint (/admin/...)
│   └── templates/
│       ├── login.html
│       └── admin/
├── logging_/
│   └── metrics_logger.py
├── data/
│   ├── users.db
│   └── logs/
├── main.py                        # Flask app entrypoint + service orchestration
└── system-name.md                 # this document
```

---

## 6. Startup Flow (what `main.py` should conceptually do)

1. Load `config.yaml`.
2. Verify cellular adapter is present and has connectivity (retry/alert if not).
3. Verify ICS is enabled on the cellular→LAN adapter pair (enable via `ics_manager` if not already configured).
4. Confirm the access point (physical router or Mobile Hotspot) is broadcasting.
5. Apply the default Windows Firewall "block all except portal+DNS" rule set via `firewall_manager`.
6. Start the DNS interceptor.
7. Start the **Flask app** (portal + auth + dashboard blueprints, single process for simplicity at this scale — run with `flask run` or a production server like `waitress` on Windows rather than the Flask dev server).
8. Start the session manager's background monitoring thread (idle timeout, ARP cross-reference, cap enforcement).
9. Start the cellular link monitor (periodic connectivity check + auto-recovery).
10. Enter steady-state: Flask serves requests, background threads handle session/link monitoring, everything logs to SQLite.
11. Graceful shutdown: revoke all sessions (remove firewall allow-rules), flush logs, stop DNS interceptor.

---

## 7. Non-Functional Considerations (Windows-specific + Zimbabwe/small-institution context)

- **Cost-effectiveness:** no need for a Raspberry Pi or dedicated router-with-firmware — runs on an existing Windows laptop/PC plus a USB 4G dongle and (optionally) a cheap AP-mode router, directly addressing the "enterprise controllers are financially out of reach" problem statement.
- **Power resilience:** Windows PC as host is less power-efficient than a Pi and less suited to 24/7 unattended operation — worth flagging as a limitation in the dissertation rather than presenting Windows as the ideal production choice; frame it as "suitable for the controlled evaluation environment this project targets" (matches Section 1.6's scope language).
- **Firewall rule scripting is the highest-risk technical component** — budget the most testing time here. If per-client `netsh`/PowerShell firewall control proves unreliable under real testing, the documented fallback is offloading just the portal/firewall layer to an OpenWrt-flashed router (running `nodogsplash`) while keeping the Flask auth/session/dashboard backend unchanged — worth mentioning as a considered alternative in the methodology even if not used, to show awareness of the tradeoff.
- **Data metering accuracy:** without dedicated per-client bandwidth accounting hardware, "data used" tracking will be approximate (e.g. periodic interface counters cross-referenced to active sessions) — state this as a known limitation rather than presenting it as precise.
- **Run Flask with a proper WSGI server**, not the built-in development server, even for the prototype demo — `waitress` (pure-Python, Windows-friendly) is the simplest production-appropriate option and avoids the dev server's stability/security warnings appearing in front of examiners.
- **No billing/multi-site:** explicitly excluded per 1.6 — resist scope creep toward these features.

---

## 8. Mapping Back to Research Questions

| Research Question | Addressed By |
|---|---|
| How can cellular data be shared in a structured, authenticated manner with low-cost hardware? | Sections 3–4: USB dongle + Windows ICS + AP-mode router + Flask-based auth stack |
| What authentication model suits a small-scale hotspot with centralized control? | Section 4.6 (centralized credential store + session token handoff) |
| Does session-based access control improve security/fairness? | Section 4.7 (idle timeout, fair-usage caps, manual revocation) — evaluate empirically by comparing against unmanaged sharing |
| How does the system perform under typical small-scale usage? | Section 4.8 logging feeds directly into performance/reliability testing (Objective 4) |

---

## 9. Next Steps

1. **Spike the firewall + DNS interception piece first**, in isolation, before writing any Flask code: confirm you can (a) get a test device to auto-redirect to a page on the Windows host, and (b) programmatically block/unblock that device's internet access via PowerShell firewall rules. This is the highest-risk, least-documented part of a Windows-hosted build — de-risk it early.
2. Decide AP approach (Mobile Hotspot vs. standalone AP-mode router) — recommend the standalone router for reliability once you've confirmed the firewall spike works.
3. Scaffold the **Flask app using the application factory pattern** with blueprints for `portal`, `auth`, `session`/dashboard — keeps the codebase organized as it grows and makes each piece independently testable, which will help in your testing/evaluation chapter.
4. Build `auth_service` + `session_manager` against SQLite early, independent of the firewall/DNS plumbing, so authentication logic can be unit-tested without needing live network hardware every time.
5. Log everything from day one — you'll want real usage data for the evaluation chapter, and it's easier to have it flowing from the start than to retrofit it later.
