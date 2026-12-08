# ESP8266 AP extender (NAT repeater)

Optional accessory firmware for ESP-12E / NodeMCU / Wemos D1 mini style ESP8266 boards: the
ESP8266 joins the Windows PC's shared Wi-Fi as a station and re-broadcasts its own SSID, NAT'ing
traffic between the two so devices out of range of the PC's own radio can still get online
through it. A small built-in UDP DNS relay forwards AP-side clients' DNS queries to the hotspot
system's DNS interceptor, so they still get redirected to the captive portal like a
directly-connected client.

**Not the same as SYSTEM.md's "Option B" bridge-mode AP.** ESP8266 can't do a true Layer-2 Wi-Fi
bridge, so this NATs instead. That has one important consequence: the Windows PC only ever sees a
single upstream IP (the ESP8266's) for every device connected to this AP. The Flask backend's
per-client session tracking, ARP-based MAC lookup, and per-IP firewall rules can't tell those
devices apart — one login unlocks the whole ESP8266 AP, and revoking that session revokes everyone
on it at once. Full detail is in the comment block at the top of `esp8266_ap_bridge.ino`.

Use this for range extension where that shared-identity trade-off is acceptable, not as a way to
add more individually-managed users.

## Flashing

1. Arduino IDE with the ESP8266 board package installed (`http://arduino.esp8266.com/stable/package_esp8266com_index.json`
   added under File > Preferences > Additional Board URLs, then installed via Boards Manager).
2. **Tools > Manage Libraries**: install **"LiquidCrystal I2C" by Frank de Brabander** (needed for
   the status LCD — see below).
3. **Tools > Board**: pick the board matching your hardware — e.g. "NodeMCU 1.0 (ESP-12E Module)"
   for a typical ESP-12E dev board.
4. **Tools > lwIP Variant**: pick a variant that is *not* "(no features)" — e.g. "v2 Higher
   Bandwidth". This is what compiles in NAT/IP-forwarding support (`lwip/napt.h`). If the build
   fails with `napt.h: No such file or directory` or `ip_napt_init` undeclared, this setting is
   almost always the cause.
5. Open `esp8266_ap_bridge.ino` and edit the top of the file:
   - `UPSTREAM_SSID` / `UPSTREAM_PASSWORD` — the network the Windows PC is broadcasting (ICS /
     Mobile Hotspot).
   - `AP_SSID` / `AP_PASSWORD` — this ESP8266's own network.
   - `DNS_RELAY_TARGET` — should match `dns.bind_ip` / `network.portal_ip` in
     `hotspot-auth-system/config/config.yaml` (default `192.168.137.1`).
6. Select the correct port, upload, then open Serial Monitor at 115200 baud to confirm: upstream
   connection succeeds, the AP starts on the same channel, NAT is enabled, and the DNS relay is
   listening.

## Status LEDs

| LED    | ESP8266 Pin (silkscreen) | GPIO  | Resistor |
| ------ | ------------------------ | ----- | -------- |
| Yellow | D2                        | GPIO4 | 220Ω     |
| Green  | D1                        | GPIO5 | 220Ω     |

Wire each LED's anode through its resistor to the pin, cathode to GND. Behavior:

- **Yellow** — solid ON while connected to `UPSTREAM_SSID` (the Windows PC's hotspot), OFF while
  disconnected or retrying.
- **Green** — blinks once per second, continuously, for as long as `ESP8266-Hotspot-Extender` (this
  board's own AP) is up — which in practice is the entire time the sketch is running, since the AP
  starts early in `setup()` regardless of upstream connection state.

`LED_YELLOW_PIN`/`LED_GREEN_PIN` in the sketch are set to the raw GPIO numbers (4 and 5) rather
than the NodeMCU `D1`/`D2` aliases, since those aliases only exist under a NodeMCU-style board
selection in Tools > Board — raw GPIO numbers compile the same way on every ESP8266 board variant
(this is what fixed a `'D2' was not declared in this scope` build error on a "Generic ESP8266
Module" board selection).

## Status LCD

| Signal | ESP8266 Pin (silkscreen) | GPIO  |
| ------ | ------------------------ | ----- |
| SDA    | D4                        | GPIO2 |
| SCL    | D3                        | GPIO0 |

A 16x2 I2C character LCD (PCF8574 backpack). Requires the "LiquidCrystal I2C" library (installed
in step 2 above). Line 1 is a live status summary (`STA:OK AP:LIVE`, etc.); line 2 rotates every 2
seconds through a short rolling log of recent events — STA connect/disconnect, AP started (with
channel), NAT enabled, and AP clients joining/leaving (tracked by polling
`WiFi.softAPgetStationNum()`, not an event handler).

If the screen stays blank, the most common cause is the I2C address: `LCD_I2C_ADDR` in the sketch
defaults to `0x27`; the other common default on these backpacks is `0x3F` — try that if `0x27`
doesn't work. Both LCD pins double as ESP8266 boot-strapping pins (GPIO0/GPIO2 must read HIGH at
boot), but since I2C idles HIGH via pull-ups on the backpack this is a standard, widely-used wiring
choice and shouldn't interfere with uploads or boot.

## Memory notes

ESP8266 has far less RAM than ESP32 (roughly 50KB usable heap vs. several hundred KB), so this
sketch keeps things conservative on purpose: `AP_MAX_CLIENTS` defaults to 4, and the NAT table
size (`NAPT` / `NAPT_PORT`) defaults to 100/10. If the board reboots or becomes unresponsive under
load, lower these further rather than raising them.

This firmware has not been flashed/tested against real hardware as part of this repo's
verification — the NAT/NAPT portion follows the standard, widely-used ESP8266 AP+STA pattern, but
treat it as a starting point to test on your actual board before relying on it.
