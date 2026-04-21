# Sky remote → PC bridge — current status

## Approach (clean room, layered)

| Layer | Purpose | Tool |
|---|---|---|
| L0 Hardware | BT/BLE radio on PC | USB BT dongle (CSR8510 / BARROT / nRF52840) |
| L1 OS stack  | BT pair, expose HID + GATT | Windows `bthserv` + `bthport.sys` |
| L2 Discovery | See advertisements + GATT services | `bleak` (Python), Wireshark + USBPcap |
| L3 Capture   | Record button → byte mapping | `01_scan.py`, `02_pair_enumerate.py`, `03_capture_buttons.py` |
| L4 HID       | Hide raw HID reports from OS, route to bridge | HidHide |
| L5 Voice     | Subscribe to custom audio GATT char | `bleak` notify, decode ADPCM/Opus |
| L6 STT       | Voice button → text → intent | Whisper.cpp / Vosk (offline) |
| L7 Dispatch  | Per-app keymap, global hotkeys | Python + AHK v2 + `pynput` |

See `architecture.mmd` for the if-then-then reflex diagram.

## Inventory of this PC

**Already installed**
- Python 3.11.3
- Wireshark (full, with BT dissectors)
- AutoHotkey v1 + v2
- `keyboard`, `pynput` python libs
- `bleak`, `pywinusb`, `hidapi` python libs (just installed)

**Not yet installed (will install once we know the remote)**
- HidHide (kernel HID filter, needs admin)
- nRF Connect for Desktop (BLE GUI explorer)
- Microsoft Bluetooth Test Platform (`btvs.exe` for HCI snooping)
- Whisper.cpp (compiled with CUDA if available)

## Hardware status (BLOCKER)

**Both Bluetooth services are stopped, no radio enumerated.**

The PC has previously paired devices for:
- BARROT BT adapter (USB VID 33FA PID 0001)
- Generic CSR8510 dongles (USB VID 0A12 PID 0001)

…but none of them are currently plugged in or powered, and `bthserv` /
`BTAGService` are stopped. We need at least one of them plugged in
before we can even scan for the remote.

## What I need from you

1. **Photo of the remote** — front and back. The model number on the back
   tells me which protocol stack to target. Acceptable models:
   - Sky Q EC201 / EC202 / URC1110 (BLE + IR)
   - Sky Glass remote (BLE only)
   - Sky Stream remote (BLE only)
   - Anything older / different — say so

2. **Plug in a Bluetooth dongle** — any of these will do for L0:
   - The CSR8510 dongle you've used before (basic but works)
   - The BARROT adapter you've used before
   - **Best**: an nRF52840 Dongle (Nordic) — ~£10, doubles as a
     packet sniffer for the harder reverse-engineering work later
   - A built-in laptop BT radio if this is a laptop

3. **Confirm**: do you want HidHide installed? It's a signed kernel
   driver that hides HID devices from the rest of Windows so the bridge
   can have the remote to itself. Without it, every button press will
   "leak" through to whatever app is in focus. With it, we have full
   control.

## What I'll do next, in order, the moment you reply

1. Run `01_scan.py` and watch the remote light up
2. Pair it via Windows Settings (or via `bleak` directly)
3. Run `02_pair_enumerate.py` to dump every GATT service + characteristic
4. Run `03_capture_buttons.py` and walk through every button on the remote
5. Build the mapping table → action dispatcher
6. Tackle the voice button (custom audio GATT, hardest part)
