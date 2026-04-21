# DIY ESP32 remote — bill of materials and build notes

A shoebox-friendly physical remote you build yourself. Plugs in over
USB, speaks the same line protocol the virtual remote speaks, slots into
the bridge daemon alongside the Sky BLE remote.

Works with anything the bridge does. No drivers, no pairing.

## Required parts

| Qty | Part                              | Why                             | Ballpark |
|----:|-----------------------------------|---------------------------------|---------:|
|   1 | ESP32 DevKitC (WROOM-32 or V1)    | MCU + USB-UART                  | £6–£9    |
|  16+| Tactile pushbuttons 6×6 mm        | The buttons                     | £3 for a pack of 50 |
|   1 | USB cable (micro-USB or USB-C to suit the board) | Power + serial  | £2       |
|   1 | Protoboard / perfboard 5×7 cm     | Wiring                          | £2       |
|   1 | Wire spool, solid core, 22 AWG    | Wiring                          | £3       |
|  6  | 10 kΩ resistors                   | External pullups for input-only pins (34–39) | 10p |

Optional for voice support:

| Qty | Part                              | Why                             | Ballpark |
|----:|-----------------------------------|---------------------------------|---------:|
|   1 | INMP441 I2S MEMS microphone       | Voice input for VOICE_FRAME events | £3–£4 |
|     | (alternatives: ICS-43434, SPH0645) | Any I2S omnidirectional MEMS mic works | |

Optional for an actual case: laser-cut acrylic or a 3D-printed shell.

## Pin map (matches the reference firmware)

Every switch goes between the labelled GPIO and GND. The firmware uses
internal pull-ups where possible.

```
 POWER         GPIO  4           DPAD_UP      GPIO 16
 TV_GUIDE      GPIO  5           DPAD_DOWN    GPIO 17
 HOME          GPIO 13           DPAD_LEFT    GPIO 18
 BACK          GPIO 14           DPAD_RIGHT   GPIO 19
                                 DPAD_CENTER  GPIO 21

 VOL_UP        GPIO 22           PLAY_PAUSE   GPIO 33  (input only, needs 10k to 3V3)
 VOL_DOWN      GPIO 23           REWIND       GPIO 34  (input only, needs 10k to 3V3)
 MUTE          GPIO 32           FAST_FWD     GPIO 35  (input only, needs 10k to 3V3)

 VOICE_PRESS   GPIO 27           (held while speaking)
```

Extra buttons (colour keys, numeric pad, etc.) can reuse any of:
25, 26 (free if no mic), or a PCF8574 I²C port-expander hung off
GPIO 21/22 if you run out. Edit `BUTTONS[]` in
`firmware/sky_remote_esp32/sky_remote_esp32.ino`.

**Avoid GPIOs 0, 2, 12, 15** — those are strap pins and using them for
buttons will cause the board to boot into the wrong mode.

## Mic wiring (optional — only if ENABLE_MIC is set to 1 in the .ino)

```
 INMP441       ESP32
  VDD    ->   3V3
  GND    ->   GND
  L/R    ->   GND      (selects LEFT channel)
  WS     ->   GPIO 25
  SCK    ->   GPIO 26
  SD     ->   GPIO 33  <-- conflicts with PLAY_PAUSE; move one of them
```

If you're fitting the mic, move `PLAY_PAUSE` off GPIO 33 before enabling
`ENABLE_MIC`.

## Flashing the firmware

1. Install the **Arduino IDE** (or Arduino CLI, or PlatformIO)
2. Add the ESP32 board package: File → Preferences → Additional board
   URLs → add `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json`
3. Tools → Board → Boards Manager → install "esp32 by Espressif Systems"
4. Tools → Board → ESP32 Arduino → "ESP32 Dev Module"
5. Tools → Port → the new COM port that appears when you plug the board in
   (CP210x or CH340 depending on the board clone)
6. Open `esp32/firmware/sky_remote_esp32/sky_remote_esp32.ino`
7. Upload
8. Open the Serial Monitor at 115200. Press any mapped button. You should
   see `BTN <LABEL>` lines.

## Using it from the bridge

```
python bridge_daemon.py --esp32 auto
```

The bridge will auto-detect the serial port by looking for a CP210x /
CH340 / FTDI VID. If you have multiple such devices, pass the explicit
COM port instead:

```
python bridge_daemon.py --esp32 COM5
```

You can run the virtual remote alongside it — they share the same event
bus and each one is treated identically:

```
python bridge_daemon.py --esp32 auto --ble XX:XX:XX:XX:XX:XX
```

(Only pass `--no-virtual` if you explicitly don't want the pygame window
to open.)
