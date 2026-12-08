/*
  ESP8266 Wi-Fi AP Extender (NAT repeater) for the Wireless Hotspot System
  =========================================================================
  For ESP-12E / NodeMCU / Wemos D1 mini style ESP8266 boards.

  Joins the Windows PC's shared Wi-Fi (the network ICS/Mobile Hotspot is
  broadcasting) as a station, then re-broadcasts its own SSID so nearby
  devices can get online through the PC's cellular uplink without being in
  range of the PC's own radio. Traffic between the two sides is NAT'd, and
  a tiny built-in DNS relay forwards AP-side clients' DNS queries to the
  hotspot system's DNS interceptor so they still get redirected to the
  captive portal like any directly-connected client.

  READ THIS BEFORE FLASHING — architectural limitation, not a bug:
  ------------------------------------------------------------------
  ESP8266 cannot do a true Layer-2 bridge over Wi-Fi. This sketch NATs
  instead, which means:

    - The Windows PC only ever sees ONE upstream IP address for this whole
      ESP8266 AP — the ESP8266's own STA IP. It cannot tell individual
      devices behind this ESP8266 apart.
    - The Flask backend's per-client session tracking, ARP-based MAC
      lookup, and per-IP Windows Firewall rules all operate on that single
      shared IP. If ONE person behind this ESP8266 logs in through the
      captive portal, the firewall opens that IP for EVERYONE behind this
      ESP8266 at once — there is no per-user enforcement on this AP.
    - Revoking one session from the admin dashboard/mobile app revokes
      internet for the whole ESP8266 AP simultaneously, not just one
      device.

  Use this where that shared-identity trade-off is acceptable (e.g. a
  single trusted range extension), not as a way to add more individually
  managed/attributable users to the system.

  Arduino IDE setup:
    1. Tools > Board: an ESP8266 board matching your hardware, e.g.
       "NodeMCU 1.0 (ESP-12E Module)" or "Generic ESP8266 Module".
    2. Tools > lwIP Variant: pick a variant that is NOT "(no features)" —
       e.g. "v2 Higher Bandwidth" — this is what compiles in NAT/IP
       forwarding support. If the build fails with "napt.h: No such file
       or directory" or "ip_napt_init was not declared", this setting is
       almost always the cause.
    3. Fill in UPSTREAM_SSID / UPSTREAM_PASSWORD below with the network
       the Windows PC is broadcasting (ICS/Mobile Hotspot SSID).
    4. Set AP_SSID / AP_PASSWORD for this ESP8266's own network.
    5. Confirm DNS_RELAY_TARGET_STR matches `dns.bind_ip` /
       `network.portal_ip` in hotspot-auth-system/config/config.yaml
       (default 192.168.137.1).
    6. Upload, then open Serial Monitor at 115200 baud to watch status.

  ESP8266 has far less RAM than ESP32 (~50KB usable heap), so the NAT
  table size below (NAPT / NAPT_PORT) is deliberately conservative. If the
  board reboots/panics under load, lower AP_MAX_CLIENTS and/or NAPT
  further rather than raising them.

  Status LEDs:
    Yellow  D2 (GPIO4)  220ohm  -- solid ON while connected to the upstream
                                    hotspot (UPSTREAM_SSID), OFF while
                                    disconnected/retrying.
    Green   D1 (GPIO5)  220ohm  -- blinks once per second continuously the
                                    whole time "ESP8266-Hotspot-Extender"
                                    (this device's own AP) is up, which is
                                    effectively the entire time the sketch
                                    is running.
    LED_YELLOW_PIN/LED_GREEN_PIN below are set to the raw GPIO numbers
    (4 and 5) rather than the NodeMCU D1/D2 aliases, since those aliases
    only exist under a NodeMCU-style board selection in Tools > Board —
    raw GPIO numbers compile the same way on every ESP8266 board variant.
    D2 on the NodeMCU/Wemos silkscreen is GPIO4; D1 is GPIO5.

  Status LCD (16x2 I2C, e.g. a PCF8574-backpack character LCD):
    SDA  D4 (GPIO2)
    SCL  D3 (GPIO0)
    Requires the "LiquidCrystal I2C" library (by Frank de Brabander) —
    install via Arduino IDE's Library Manager if you don't have it.
    Line 1 is a live status summary (STA link / AP state); line 2 rotates
    through a short rolling log of recent events (STA connect/disconnect,
    AP started, NAT enabled, AP clients joining/leaving) a couple of
    seconds at a time. If nothing shows on the display, double check the
    I2C address below (0x27 and 0x3F are the two common defaults for
    these backpacks — try the other one if the screen stays blank).
*/

#include <ESP8266WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

extern "C" {
  #include "lwip/napt.h"
  #include "lwip/dns.h"
}

// ---- Upstream network: the Windows PC's shared Wi-Fi ----
#define UPSTREAM_SSID     "hotspot-esp"
#define UPSTREAM_PASSWORD "12345678"

// ---- This ESP8266's own access point ----
#define AP_SSID        "ESP8266-Hotspot-Extender"
#define AP_PASSWORD    "changeme123"   // 8+ chars for WPA2, or "" for an open network
#define AP_MAX_CLIENTS 4               // keep modest — ESP8266 RAM is tight

// AP-side addressing (the subnet this ESP8266 hands out to its own clients)
static const IPAddress AP_IP(192, 168, 4, 1);
static const IPAddress AP_GATEWAY(192, 168, 4, 1);
static const IPAddress AP_SUBNET(255, 255, 255, 0);

// Where AP-side DNS queries get relayed to — the hotspot system's DNS
// interceptor, so unauthenticated devices behind this ESP8266 still land
// on the captive portal.
static const IPAddress DNS_RELAY_TARGET(192, 168, 137, 1);
const uint16_t DNS_PORT = 53;

// Conservative NAT table size for ESP8266's limited RAM.
#define NAPT      100
#define NAPT_PORT 10

// Status LEDs (see the "Status LEDs" note above for wiring).
// Raw GPIO numbers (not the D1/D2 NodeMCU aliases) so this compiles regardless
// of board variant selected under Tools > Board. D2 = GPIO4, D1 = GPIO5.
#define LED_YELLOW_PIN 4
#define LED_GREEN_PIN  5
const unsigned long GREEN_BLINK_INTERVAL_MS = 1000;

// Status LCD (see the "Status LCD" note above for wiring). D4 = GPIO2,
// D3 = GPIO0 — raw GPIO numbers for the same board-portability reason as
// the LEDs above.
#define LCD_SDA_PIN  2
#define LCD_SCL_PIN  0
#define LCD_I2C_ADDR 0x27
#define LCD_COLS     16
#define LCD_ROWS     2
#define LOG_BUFFER_SIZE 8
const unsigned long LOG_ROTATE_INTERVAL_MS = 2000;

const unsigned long STA_CONNECT_TIMEOUT_MS = 20000;
const unsigned long STA_RETRY_INTERVAL_MS  = 5000;
const unsigned long DNS_FORWARD_TIMEOUT_MS = 2000;

bool natEnabled = false;
bool naptInitialized = false;
bool apStarted = false;
bool wasStaConnected = false;
unsigned long lastRetryAttempt = 0;
unsigned long lastGreenToggle = 0;
bool greenLedState = false;
int lastApClientCount = 0;

WiFiUDP dnsListener;
WiFiUDP dnsForwarder;
LiquidCrystal_I2C lcd(LCD_I2C_ADDR, LCD_COLS, LCD_ROWS);

String logBuffer[LOG_BUFFER_SIZE];
int logCount = 0;
int logWriteIndex = 0;
int logDisplayOffset = 0;
unsigned long lastLogRotate = 0;
String lastLcdStatusLine = "";
String lastLcdLogLine = "";

// Appends a short event to the rolling log the LCD's second line cycles
// through. Kept independent of Serial logging so the LCD stays useful even
// without a serial monitor attached.
void addLog(const String &msg) {
  logBuffer[logWriteIndex] = msg;
  logWriteIndex = (logWriteIndex + 1) % LOG_BUFFER_SIZE;
  if (logCount < LOG_BUFFER_SIZE) logCount++;
  logDisplayOffset = 0;
  lastLogRotate = millis();
}

String padToWidth(String s, int width) {
  if (s.length() > (unsigned int)width) return s.substring(0, width);
  while (s.length() < (unsigned int)width) s += ' ';
  return s;
}

void initLcd() {
  Wire.begin(LCD_SDA_PIN, LCD_SCL_PIN);
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print(padToWidth("Hotspot Extender", LCD_COLS));
  lcd.setCursor(0, 1);
  lcd.print(padToWidth("Starting...", LCD_COLS));
}

// Line 1: live STA/AP status summary. Line 2: rotates through addLog()'s
// recent entries. Both only rewrite the display when their content
// actually changes, to avoid flooding the I2C bus every loop() tick.
void serviceLcd() {
  String staState = (WiFi.status() == WL_CONNECTED) ? "OK" : "--";
  String apState = apStarted ? "LIVE" : "--";
  String statusLine = padToWidth("STA:" + staState + " AP:" + apState, LCD_COLS);
  if (statusLine != lastLcdStatusLine) {
    lastLcdStatusLine = statusLine;
    lcd.setCursor(0, 0);
    lcd.print(statusLine);
  }

  if (logCount == 0) return;

  unsigned long now = millis();
  if (now - lastLogRotate >= LOG_ROTATE_INTERVAL_MS) {
    lastLogRotate = now;
    logDisplayOffset = (logDisplayOffset + 1) % logCount;
  }

  int idx = (logWriteIndex - 1 - logDisplayOffset + LOG_BUFFER_SIZE * 2) % LOG_BUFFER_SIZE;
  String logLine = padToWidth(logBuffer[idx], LCD_COLS);
  if (logLine != lastLcdLogLine) {
    lastLcdLogLine = logLine;
    lcd.setCursor(0, 1);
    lcd.print(logLine);
  }
}

// Yellow reflects live STA connection state; green blinks steadily for as
// long as our own AP has been started. Non-blocking (millis()-based) so it
// keeps blinking even while connectUpstream() is busy-waiting on a retry.
void serviceStatusLeds() {
  digitalWrite(LED_YELLOW_PIN, WiFi.status() == WL_CONNECTED ? HIGH : LOW);

  if (!apStarted) {
    digitalWrite(LED_GREEN_PIN, LOW);
    return;
  }

  unsigned long now = millis();
  if (now - lastGreenToggle >= GREEN_BLINK_INTERVAL_MS) {
    lastGreenToggle = now;
    greenLedState = !greenLedState;
    digitalWrite(LED_GREEN_PIN, greenLedState ? HIGH : LOW);
  }
}

// Polls the AP client count and logs joins/leaves — ESP8266WiFi doesn't
// need an event handler for this, a simple per-loop diff is enough at this
// scale.
void serviceApClientLog() {
  if (!apStarted) return;
  int count = WiFi.softAPgetStationNum();
  if (count != lastApClientCount) {
    if (count > lastApClientCount) {
      addLog("AP client joined (" + String(count) + ")");
    } else {
      addLog("AP client left (" + String(count) + ")");
    }
    lastApClientCount = count;
  }
}

void connectUpstream() {
  Serial.printf("Connecting to upstream SSID \"%s\"...\n", UPSTREAM_SSID);
  WiFi.begin(UPSTREAM_SSID, UPSTREAM_PASSWORD);

  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < STA_CONNECT_TIMEOUT_MS) {
    delay(250);
    Serial.print(".");
    serviceStatusLeds();
  }
  Serial.println();
  serviceStatusLeds();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("Upstream connected. STA IP: %s  Channel: %d\n",
                  WiFi.localIP().toString().c_str(), WiFi.channel());
    addLog("STA connected");
    wasStaConnected = true;
  } else {
    Serial.println("Upstream connection failed — will retry in the background.");
    addLog("STA connect failed");
    wasStaConnected = false;
  }
}

void startAccessPoint() {
  WiFi.softAPConfig(AP_IP, AP_GATEWAY, AP_SUBNET);

  // ESP8266 has a single radio: the AP channel gets synced to whatever
  // channel the STA link is using once connected.
  int channel = (WiFi.status() == WL_CONNECTED) ? WiFi.channel() : 1;
  WiFi.softAP(AP_SSID, AP_PASSWORD, channel, 0, AP_MAX_CLIENTS);
  apStarted = true;
  addLog("AP started ch" + String(channel));

  Serial.printf("AP \"%s\" started on channel %d. AP IP: %s\n",
                AP_SSID, channel, WiFi.softAPIP().toString().c_str());
}

void enableNat() {
  if (natEnabled || WiFi.status() != WL_CONNECTED) return;

  if (!naptInitialized) {
    ip_napt_init(NAPT, NAPT_PORT);
    naptInitialized = true;
  }
  ip_napt_enable(AP_IP, 1);
  natEnabled = true;
  addLog("NAT enabled");
  Serial.println("NAT enabled — AP clients are now routed through the upstream connection.");
}

void startDnsRelay() {
  dnsListener.begin(DNS_PORT);
  Serial.printf("DNS relay listening on port %d, forwarding to %s\n",
                DNS_PORT, DNS_RELAY_TARGET.toString().c_str());
}

// Forwards each DNS packet from an AP-side client to DNS_RELAY_TARGET and
// relays the response back. Simple synchronous proxy — adequate for the
// small number of clients this kind of extender AP is meant for.
void serviceDnsRelay() {
  int packetSize = dnsListener.parsePacket();
  if (packetSize <= 0) return;

  IPAddress clientIp = dnsListener.remoteIP();
  uint16_t clientPort = dnsListener.remotePort();

  static uint8_t buf[512];
  int len = dnsListener.read(buf, sizeof(buf));
  if (len <= 0) return;

  dnsForwarder.begin(0);
  dnsForwarder.beginPacket(DNS_RELAY_TARGET, DNS_PORT);
  dnsForwarder.write(buf, len);
  dnsForwarder.endPacket();

  unsigned long start = millis();
  int respLen = 0;
  while (millis() - start < DNS_FORWARD_TIMEOUT_MS) {
    respLen = dnsForwarder.parsePacket();
    if (respLen > 0) break;
    delay(5);
  }

  if (respLen > 0) {
    static uint8_t respBuf[512];
    int rl = dnsForwarder.read(respBuf, sizeof(respBuf));
    dnsListener.beginPacket(clientIp, clientPort);
    dnsListener.write(respBuf, rl);
    dnsListener.endPacket();
  }

  dnsForwarder.stop();
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\nESP8266 Wi-Fi AP Extender starting...");

  pinMode(LED_YELLOW_PIN, OUTPUT);
  pinMode(LED_GREEN_PIN, OUTPUT);
  digitalWrite(LED_YELLOW_PIN, LOW);
  digitalWrite(LED_GREEN_PIN, LOW);

  initLcd();

  WiFi.mode(WIFI_AP_STA);

  connectUpstream();
  startAccessPoint();
  enableNat();
  startDnsRelay();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    if (wasStaConnected) {
      addLog("STA disconnected");
      wasStaConnected = false;
    }
    natEnabled = false;
    if (millis() - lastRetryAttempt > STA_RETRY_INTERVAL_MS) {
      lastRetryAttempt = millis();
      Serial.println("Upstream link down — retrying...");
      connectUpstream();
      if (WiFi.status() == WL_CONNECTED) {
        enableNat();
      }
    }
  } else {
    enableNat();
  }

  serviceStatusLeds();
  serviceApClientLog();
  serviceLcd();
  serviceDnsRelay();
}
