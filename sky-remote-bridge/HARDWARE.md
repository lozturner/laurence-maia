# Bluetooth dongle recommendation

You said you don't have a BT radio active. Here's what to buy and why,
ranked best→worst for **this specific project**.

## #1 — Nordic nRF52840 USB Dongle (PCA10059) — strongly recommended

- **~£10–£12** from Mouser, DigiKey, Pimoroni, The Pi Hut, Amazon
- Search term: "nRF52840 Dongle PCA10059 Nordic"
- This is the dongle that pays for itself three times over for this project:
  1. Acts as a normal Windows BT radio (with Nordic's USB CDC firmware,
     Windows sees it as a BT host — works like any dongle)
  2. **Reflashable as a BLE sniffer** in 30 seconds via nRF Connect for
     Desktop, then Wireshark sees every advertisement and every GATT
     packet from the remote in plaintext. This is critical for the
     voice button reverse engineering — without packet capture, we're
     guessing at the audio framing.
  3. Reflashable as a custom BLE peripheral if we ever want to spoof a
     Sky box back at the remote (rarely needed but useful escape hatch).

- Ships with a programmable LED + button, USB-A male connector, no extras
  needed. Plug straight into a USB port.

## #2 — TP-Link UB500 (Realtek RTL8761B) — easy fallback

- **~£8** from Amazon UK, Argos, Currys, etc.
- Driverless on Windows 10/11 (just plug in)
- BT 5.0, BLE supported, dual-mode
- **Cannot sniff** — only acts as a host. Fine for the talking-to-the-
  remote half of the project, useless for the audio reverse engineering.
- Buy this if you want something working today and can borrow/buy an
  nRF dongle later only if we hit a wall on the voice button.

## #3 — Anything labelled "CSR8510" / "CSR 4.0"

- **~£5** on Amazon
- These are the cheapest dongles in existence. They work with Windows but
  the BLE support is shaky on some clones; some are CSR-rebranded chips
  that don't expose proper LE features.
- Only buy if you literally cannot get the others.

## What to do once it arrives

1. Plug it in. Windows should auto-install the driver and start
   `bthserv`. If not, ping me and I'll walk through Device Manager.
2. Run `python 01_scan.py` from this directory.
3. Send me the photo of the remote (front + back, clear shot of the
   model number).
4. We'll go from there.

## What I'm doing while you wait for delivery

- Building out the rest of the bridge skeleton (`02_pair_enumerate.py`,
  `03_capture_buttons.py`, `bridge_daemon.py`, AHK action layer)
- Installing HidHide (in progress now — UAC prompt incoming)
- Letting the research agent finish digging up any prior Sky-remote work
- Drafting the per-application keymap config format
