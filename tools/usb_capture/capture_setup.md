# USB-HID Capture Playbook

## Prerequisites

- Wireshark (current stable) installed, which bundles USBPcap and `tshark`.
- A live MSI Center able to change the board's LEDs. Verify before capturing.

## Identify the right USBPcap interface

Run (PowerShell, no admin needed for listing):

    tshark -D

Each USBPcap interface is one USB root hub. The LED HID device sits on one of them.
Tip: `Get-PnpDevice -PresentOnly | Where-Object { $_.Class -eq "HIDClass" }` shows which
hub each HID device hangs off; map that to a USBPcap interface number.

The MSI Mystic Light HID we are targeting is confirmed at **VID=0x1462, PID=0x7D93**
(product string ``MYSTIC LIGHT ``). The Wireshark display filter
``usb.idVendor == 0x1462 && usb.idProduct == 0x7d93`` will pre-filter just that device
once you load the capture.

## Capture sequence

Use a known, scripted MSI Center action so we can correlate packets to actions later.

1. Open MSI Center, navigate to Mystic Light, set ALL areas to a known baseline
   (e.g. all "NoAnimation", red).
2. Start tshark capture with a hub filter (replace `USBPcap1` with your interface):

       tshark -i USBPcap1 -w tools/usb_capture/captures/baseline-then-changes.pcap -F pcap

3. In MSI Center, perform exactly these actions, waiting ~2 seconds between each:
   1. PCH        -> red
   2. Audio Line -> green
   3. JRGB1      -> blue
   4. JARGB_V2_1 -> magenta
   5. JARGB_V2_2 -> yellow
   6. JARGB_V2_2 -> Rainbow (mode change)

4. Stop the capture (Ctrl+C in the tshark window).
5. The file is now at `tools/usb_capture/captures/baseline-then-changes.pcap`.

## Annotate

Create `tools/usb_capture/captures/baseline-then-changes.txt` describing
exactly what was done and at roughly what timestamp (eyeballing is fine —
the analysis script aligns on big bursts of HID writes).
