/*
 * sky_remote_esp32.ino
 *
 * DIY ESP32 remote firmware that talks the same line protocol as the
 * virtual remote and the BLE source.  Plug via USB, open the host
 * bridge daemon with --esp32 auto, done.
 *
 * Hardware (see esp32/HARDWARE.md):
 *   - ESP32 DevKitC (any flavour; WROOM-32 is fine)
 *   - 20 tactile switches wired to GPIOs listed in BUTTON_PINS below
 *   - Optional: INMP441 I2S MEMS mic on GPIO 25/26/27 for voice
 *
 * Line protocol (newline-terminated UTF-8, 115200 8N1):
 *   HELLO sky-remote-esp32/0.1
 *   BTN_DOWN <LABEL>
 *   BTN_UP   <LABEL>
 *   BTN      <LABEL>
 *   VOICE_START
 *   VOICE_FRAME <base64 of 320 bytes raw s16le 16kHz mono (20 ms frame)>
 *   VOICE_END
 *   BYE
 *
 * Label set must match core/events.py BUTTONS.
 *
 * Build in Arduino IDE:
 *   Tools -> Board -> ESP32 Arduino -> "ESP32 Dev Module"
 *   Tools -> Port  -> (the COMx that appears when the board is plugged in)
 *   Upload.
 */

#include <Arduino.h>

// --- Button mapping -------------------------------------------------------
// Pick any free GPIOs; avoid GPIO 0, 2, 12, 15 if possible (strap pins).
// Wire each switch between the GPIO and GND. We use INPUT_PULLUP so an
// open switch reads HIGH and a closed switch reads LOW.
struct ButtonDef {
  uint8_t pin;
  const char *label;
};

static const ButtonDef BUTTONS[] = {
  { 4,  "POWER" },
  { 5,  "TV_GUIDE" },
  { 13, "HOME" },
  { 14, "BACK" },

  { 16, "DPAD_UP" },
  { 17, "DPAD_DOWN" },
  { 18, "DPAD_LEFT" },
  { 19, "DPAD_RIGHT" },
  { 21, "DPAD_CENTER" },

  { 22, "VOL_UP" },
  { 23, "VOL_DOWN" },
  { 32, "MUTE" },

  { 33, "PLAY_PAUSE" },
  { 34, "REWIND" },            // 34/35/36/39 are INPUT ONLY - no pullup
  { 35, "FAST_FORWARD" },

  // Voice button - held while speaking
  { 27, "VOICE_PRESS" },
};
static const size_t BUTTON_COUNT = sizeof(BUTTONS) / sizeof(BUTTONS[0]);

// Pins 34-39 are input-only with no internal pull-ups - add external 10k
// pull-ups to 3V3 on the PCB for those lines.
static bool needsExternalPullup(uint8_t pin) {
  return pin >= 34 && pin <= 39;
}

static bool lastState[BUTTON_COUNT];
static uint32_t lastChange[BUTTON_COUNT];
static const uint32_t DEBOUNCE_MS = 15;

// --- Optional I2S microphone (INMP441) ------------------------------------
// If you don't fit the mic, leave ENABLE_MIC off — the board still works as
// a button-only remote.
#define ENABLE_MIC 0

#if ENABLE_MIC
#include <driver/i2s.h>
static const i2s_port_t MIC_PORT = I2S_NUM_0;
static const int MIC_BCK  = 26;
static const int MIC_WS   = 25;
static const int MIC_DATA = 33;  // careful: 33 is also a button pin above;
                                  // rewire if ENABLE_MIC is on.
static const int MIC_RATE = 16000;
static const int FRAME_SAMPLES = 320;  // 20 ms @ 16 kHz

static int16_t micFrame[FRAME_SAMPLES];

static void micBegin() {
  i2s_config_t cfg = {};
  cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  cfg.sample_rate = MIC_RATE;
  cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
  cfg.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT;
  cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
  cfg.dma_buf_count = 4;
  cfg.dma_buf_len = FRAME_SAMPLES;
  cfg.use_apll = false;
  i2s_pin_config_t pins = {};
  pins.bck_io_num = MIC_BCK;
  pins.ws_io_num = MIC_WS;
  pins.data_out_num = I2S_PIN_NO_CHANGE;
  pins.data_in_num = MIC_DATA;
  i2s_driver_install(MIC_PORT, &cfg, 0, NULL);
  i2s_set_pin(MIC_PORT, &pins);
}

static bool micReadFrame() {
  static int32_t raw[FRAME_SAMPLES];
  size_t bytes = 0;
  esp_err_t err = i2s_read(MIC_PORT, raw, sizeof(raw), &bytes, 0);
  if (err != ESP_OK || bytes < sizeof(raw)) return false;
  // INMP441 provides 24-bit samples left-justified in 32 bits.
  // Shift to 16-bit.
  for (int i = 0; i < FRAME_SAMPLES; ++i) {
    micFrame[i] = (int16_t)(raw[i] >> 14);
  }
  return true;
}
#endif

// --- Base64 encoder (self-contained) --------------------------------------
static const char B64[] =
  "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static void base64Encode(const uint8_t *in, size_t n, String &out) {
  out.reserve(((n + 2) / 3) * 4);
  for (size_t i = 0; i < n; i += 3) {
    uint32_t v = in[i] << 16;
    if (i + 1 < n) v |= in[i + 1] << 8;
    if (i + 2 < n) v |= in[i + 2];
    out += B64[(v >> 18) & 0x3F];
    out += B64[(v >> 12) & 0x3F];
    out += (i + 1 < n) ? B64[(v >> 6) & 0x3F] : '=';
    out += (i + 2 < n) ? B64[v & 0x3F]       : '=';
  }
}

// --- Setup + loop ---------------------------------------------------------
static bool voiceActive = false;

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println("HELLO sky-remote-esp32/0.1");

  for (size_t i = 0; i < BUTTON_COUNT; ++i) {
    if (needsExternalPullup(BUTTONS[i].pin)) {
      pinMode(BUTTONS[i].pin, INPUT);
    } else {
      pinMode(BUTTONS[i].pin, INPUT_PULLUP);
    }
    lastState[i] = true;
    lastChange[i] = 0;
  }

#if ENABLE_MIC
  micBegin();
#endif
}

void loop() {
  uint32_t now = millis();

  for (size_t i = 0; i < BUTTON_COUNT; ++i) {
    bool state = digitalRead(BUTTONS[i].pin) == HIGH;
    if (state == lastState[i]) continue;
    if (now - lastChange[i] < DEBOUNCE_MS) continue;
    lastChange[i] = now;
    lastState[i] = state;

    const char *lab = BUTTONS[i].label;
    bool pressed = !state;  // active low

    // Voice button is special: START on press, END on release, and while
    // it's held we stream audio frames.
    if (strcmp(lab, "VOICE_PRESS") == 0) {
      if (pressed) {
        Serial.println("VOICE_START");
        voiceActive = true;
      } else {
        Serial.println("VOICE_END");
        voiceActive = false;
      }
      continue;
    }

    if (pressed) {
      Serial.print("BTN_DOWN ");
      Serial.println(lab);
    } else {
      Serial.print("BTN_UP ");
      Serial.println(lab);
      Serial.print("BTN ");
      Serial.println(lab);
    }
  }

#if ENABLE_MIC
  if (voiceActive && micReadFrame()) {
    String b64;
    base64Encode(reinterpret_cast<uint8_t *>(micFrame), sizeof(micFrame), b64);
    Serial.print("VOICE_FRAME ");
    Serial.println(b64);
  }
#else
  delay(1);
#endif
}
