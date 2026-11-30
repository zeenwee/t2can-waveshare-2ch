#pragma once

// ─────────────────────────────────────────────────────────────
// Captive portal for the dashboard AP
//
// Without this, joining the T2CAN hotspot leaves the phone on a network with no
// internet and no prompt: iOS/Android show a "no internet" warning, often drop
// the network again, and the user has to type 192.168.4.1 by hand.
//
// With a DNS server that answers every name with the AP address plus the OS
// probe URLs answered with a redirect, the phone opens the dashboard sheet by
// itself, exactly like a hotel network.
//
// Boundaries that keep this safe:
//   · Only runs while the SoftAP is up. In STA mode with a working uplink the
//     DNS server is stopped, so DNS for the real network is never hijacked.
//   · The dashboard, API, /update and the static assets are real routes and
//     are matched first; this only handles the ones nothing else claimed.
//   · After a client has loaded the dashboard, Apple's probe answers with the
//     Success page so the phone stops treating the AP as "captive" and does
//     not drop the Wi-Fi when the sheet is dismissed.
// ─────────────────────────────────────────────────────────────

#include <Arduino.h>
#include <DNSServer.h>
#include <WiFi.h>

#define CAPTIVE_DNS_PORT 53
#define CAPTIVE_MAX_CLIENTS 8

// Byte-for-byte what http://captive.apple.com/hotspot-detect.html serves.
static const char CAPTIVE_APPLE_SUCCESS_BODY[] =
    "<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>\n";

static DNSServer captiveDnsServer;
static bool captiveDnsActive = false;
static uint32_t captiveClients[CAPTIVE_MAX_CLIENTS] = {};
static uint8_t captiveClientNext = 0;
static bool captiveClientSeen = false;

static bool captiveClientKnown(uint32_t ip) {
  if (ip == 0) return false;
  for (uint8_t i = 0; i < CAPTIVE_MAX_CLIENTS; i++)
    if (captiveClients[i] == ip) return true;
  return false;
}

static void captiveClientNote(uint32_t ip) {
  if (ip == 0 || captiveClientKnown(ip)) return;
  captiveClients[captiveClientNext] = ip;
  captiveClientNext = (uint8_t)((captiveClientNext + 1u) % CAPTIVE_MAX_CLIENTS);
  captiveClientSeen = true;
}

static void captivePortalStart() {
  if (captiveDnsActive) return;
  if (!captiveDnsServer.start(CAPTIVE_DNS_PORT, "*", WiFi.softAPIP())) {
    T2CAN_SERIAL_PRINTLN("Captive: DNS start failed (dashboard still reachable by IP)");
    return;
  }
  captiveDnsActive = true;
  T2CAN_SERIAL_PRINTF("Captive: portal up · AP %s · all names -> dashboard\n",
                      WiFi.softAPIP().toString().c_str());
}

static void captivePortalStop() {
  if (!captiveDnsActive) return;
  captiveDnsServer.stop();
  captiveDnsActive = false;
}

// The lure is only correct while the AP is the phone's only way out. Once the
// STA side has an uplink, hijacking DNS would black-hole the phone's internet
// exactly like an unconfigured AP did: stop the server and keep the dashboard
// reachable on its real address.
static void captivePortalSync(bool staUplinkUp) {
  if (staUplinkUp) {
    captivePortalStop();
  } else {
    captivePortalStart();
  }
}

// The OS probe answer is only suppressed before the dashboard has ever been
// opened. After the very first client loads it, telling Apple the network is
// fine is what stops iOS from dropping the Wi-Fi; reapplying that rule after an
// uplink drop would keep unopened clients offline for good.
static bool captiveClientEverSeen() { return captiveClientSeen; }

// Served from the web task loop, so it must not block.
static void captivePortalService() {
  if (captiveDnsActive) captiveDnsServer.processNextRequest();
}

// True for the OS connectivity probes that must be redirected (or answered
// with Success once the dashboard has been seen).
static bool captiveIsProbePath(const String &path) {
  return path == "/hotspot-detect.html" ||
         path == "/library/test/success.html" ||
         path == "/generate_204" ||
         path == "/gen_204" ||
         path == "/connecttest.txt" ||
         path == "/redirect" ||
         path == "/ncsi.txt" ||
         path == "/canonical.html" ||
         path == "/success.txt";
}

// Answer a request that no real route matched. Returns true when it replied.
// `host` is the Host header: a request for the AP's own address is someone
// deliberately using the dashboard, not the captive lure.
static bool captiveHandleNotFound(const String &path, const String &host,
                                  const String &userAgent, uint32_t clientIp) {
  if (!captiveDnsActive) return false;

  const String apIp = WiFi.softAPIP().toString();
  const bool appleProbe =
      userAgent.indexOf("CaptiveNetworkSupport") >= 0 ||
      path == "/hotspot-detect.html" ||
      path == "/library/test/success.html";

  // Apple ends the captive state once it gets the Success page. Only do that
  // after this client actually opened the dashboard, otherwise the phone would
  // consider the Wi-Fi usable and never show the sheet.
  if (appleProbe && (captiveClientKnown(clientIp) || captiveClientEverSeen())) {
    server.send(200, "text/html", CAPTIVE_APPLE_SUCCESS_BODY);
    return true;
  }

  // Someone typed the AP address but hit an unknown path: plain 404 text
  // rather than bouncing them in a redirect loop.
  const bool hostIsAp = host.length() == 0 || host.startsWith(apIp);
  if (!appleProbe && !captiveIsProbePath(path) && hostIsAp) {
    server.send(404, "text/plain", "Not found");
    return true;
  }

  // Everything else is the captive lure: send it to the dashboard.
  server.sendHeader("Location", String("http://") + apIp + "/", true);
  server.sendHeader("Cache-Control", "no-store");
  server.send(302, "text/plain", "");
  return true;
}
