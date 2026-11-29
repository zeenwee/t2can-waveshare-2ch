#pragma once

// ─────────────────────────────────────────────────────────────
// OTA rollback guard
//
// The ESP32-S3 bootloader in this core has CONFIG_APP_ROLLBACK_ENABLE=y, so a
// freshly OTA'd image can stay PENDING_VERIFY and be rolled back if it never
// proves itself. Without help that protection is dead: the Arduino core marks
// the image valid inside initArduino(), before setup() runs, so an image that
// panics in setup() or stalls in the first seconds boot-loops forever instead
// of falling back to the firmware that was working.
//
// This module overrides the weak verifyRollbackLater() hook and keeps the
// image unconfirmed until BOTH are true:
//   1. OTA_SELF_VERIFY_MS of uptime have passed, and
//   2. the boot got past CAN init and the web server came up.
//
// Any reset before that (panic, watchdog, brownout, power cut) leaves the
// image PENDING_VERIFY, and the bootloader boots the previous slot on the next
// power-up. That turns a bad flash from "dead module in the car" into "it came
// back on the old firmware by itself" - which matters far more here than on a
// desk, because the board is behind a dashboard.
//
// Deliberate restarts (profile change, factory reset, /update finishing) call
// otaRollbackConfirm() first: a reset while pending would roll back an image
// that is in fact fine.
// ─────────────────────────────────────────────────────────────

#include <Arduino.h>
#include <esp_ota_ops.h>

#define OTA_SELF_VERIFY_MS 30000u  // uptime before a new image may be trusted

// Keep the image unconfirmed so the bootloader can still roll it back.
extern "C" bool verifyRollbackLater() { return true; }

static bool otaRollbackPending = false;
static uint32_t otaRollbackStartMs = 0;
static bool otaRollbackBootOk = false;

// Call once, early in setup().
static void otaRollbackBegin() {
  otaRollbackPending = false;
  otaRollbackBootOk = false;
  const esp_partition_t *running = esp_ota_get_running_partition();
  if (!running) return;
  esp_ota_img_states_t state;
  if (esp_ota_get_state_partition(running, &state) != ESP_OK) return;
  if (state == ESP_OTA_IMG_PENDING_VERIFY) {
    otaRollbackPending = true;
    otaRollbackStartMs = (uint32_t)millis();
    T2CAN_SERIAL_PRINTF("[OTA] new image on %s · confirming after %u ms\n",
                        running->label, (unsigned)OTA_SELF_VERIFY_MS);
  }
}

// Called by setup() once CAN init and the web task are up. A boot that never
// reaches this point is never confirmed.
static void otaRollbackMarkBootHealthy() { otaRollbackBootOk = true; }

static bool otaRollbackIsPending() { return otaRollbackPending; }

// Confirm now: before every deliberate restart, and from the runtime tick.
static void otaRollbackConfirm(const char *why) {
  if (!otaRollbackPending) return;
  if (esp_ota_mark_app_valid_cancel_rollback() == ESP_OK) {
    otaRollbackPending = false;
    T2CAN_SERIAL_PRINTF("[OTA] image confirmed (%s)\n", why);
  } else {
    T2CAN_SERIAL_PRINTF("[OTA] WARN: could not confirm image (%s)\n", why);
  }
}

// Call from loop(). Confirms only after the uptime gate AND a healthy boot.
static void otaRollbackTick() {
  if (!otaRollbackPending || !otaRollbackBootOk) return;
  if ((uint32_t)(millis() - otaRollbackStartMs) < OTA_SELF_VERIFY_MS) return;
  otaRollbackConfirm("runtime healthy");
}

// Human-readable state for /api/system/... diagnostics.
static const char *otaRollbackStateName() {
  if (otaRollbackPending) {
    return otaRollbackBootOk ? "pending-verify" : "pending-verify-boot";
  }
  return "valid";
}
