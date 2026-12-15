<h1 align="center">XiaoAi Mesh & Bluetooth Audio Connector</h1>

<p align="center">
  <a href="./README.md">中文</a> | <b>English</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/OS-Windows%2010%20%2F%2011-0078D6?style=flat-square&logo=windows" alt="OS: Windows 10/11" />
  <img src="https://img.shields.io/badge/Daily%20Tool-Zero--Dependency%20.cmd-2EA44F?style=flat-square" alt="Zero-Dependency Single .cmd" />
  <img src="https://img.shields.io/badge/Privilege-No%20Admin%20Required-blue?style=flat-square" alt="No Admin Required" />
  <img src="https://img.shields.io/badge/Tested%20On-XiaoAi%20Play%20Enhanced%20(L05C)-FF6900?style=flat-square" alt="Tested On L05C" />
  <img src="https://img.shields.io/badge/License-MIT-lightgrey?style=flat-square" alt="License: MIT" />
</p>

A zero-dependency, non-admin Windows Bluetooth A2DP silent reconnect utility and automated BTVS / Wireshark packet-capture diagnostics suite. It invokes Windows Core Audio `IKsControl::KsProperty` (`KSPROPSETID_BtAudio / KSPROPERTY_ONESHOT_RECONNECT`, with a `DeviceIoControl` Route A fallback) to bypass Windows 11 Bluetooth UI and host-side SDP blocks—useful both for reconnecting a Xiaomi XiaoAi Speaker Play Enhanced Edition in its dual-mode anomaly state and as a **general-purpose zero-dependency Windows Bluetooth A2DP silent reconnect tool**.

> [!IMPORTANT]
> **Verified Speaker-Side Boundary**: Currently tested only on **Xiaomi XiaoAi Speaker Play Enhanced Edition (Model L05C, Bestechnic BES2300 SoC, Firmware `1.68.2`) + Windows 11**.  
> In clean Bluetooth Mesh Gateway mode (after manual mode switching, power-cycle cold reboot, or overnight idle), the speaker disables BR/EDR `Page Scan` and host paging fails with `Page Timeout (0x04)` after `5.12s`. Dual-mode coexistence requires the speaker to be in an anomalous firmware state ("BLE Mesh online + empty `Remote Name` + BR/EDR `Page Scan` and `AVDTP` listener left open"). Because the L05C runs a closed-source RTOS with no SSH/ADB, a 100% reliable speaker-side trigger into that state has not yet been isolated—community findings via [Issues](../../issues) are welcome.

---

## Findings & Two-Layer Mechanism

Windows forensics, controlled A/B experiments, and HCI/L2CAP packet captures isolate two distinct layers behind dual-mode coexistence:

1. **Speaker Side (Firmware Anomaly Boundary)**:
   - Under normal operation, the L05C (Bestechnic BES2300 SoC, Firmware `1.68.2`) tears down or reboots when switching between Bluetooth Audio and Bluetooth Mesh Gateway. In clean Mesh Gateway mode, BR/EDR `Page Scan` is off, and every `HCI Create Connection (0x0405)` from the PC expires at the standard `5.12s` (`0x2000 slots`) with `Status: Page Timeout (0x04)`.
   - When the speaker enters the anomalous firmware state ("BLE Mesh online + empty BR/EDR `Remote Name` + BR/EDR `Page Scan` and `AVDTP (PSM 0x0019)` listener left open"), it stays connectable indefinitely across repeated PC-side disconnects as long as the speaker is neither rebooted nor mode-toggled in the app.
2. **Windows Side (What This Tool Solves)**:
   - In that speaker anomaly state, Windows 11 Quick Settings / Settings blocks connection attempts ("That didn't work") due to the empty `Remote Name`.
   - This tool invokes native Core Audio `IMMDeviceEnumerator -> IDeviceTopology -> IKsControl::KsProperty` (`KSPROPSETID_BtAudio / KSPROPERTY_ONESHOT_RECONNECT`, no admin required, with `CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY)` Route A fallback), bypassing Windows UI checks and host-side SDP discovery to establish full A2DP SBC stereo audio + AVRCP control in ~`1.2–4.4s`.
   - **General-Purpose Use**: Even outside the XiaoAi scenario, `xiaoai-connect.cmd` works as a **zero-dependency, non-admin Windows Bluetooth A2DP silent reconnect tool** for any paired Bluetooth audio device (pass its MAC on the command line), while `diagnostics/` provides an automated BTVS + `tshark` capture & dissection suite.

> For the full technical deep-dive, Windows forensics, controlled experiments, and Wireshark packet analysis, see the blog post: https://www.ybjun.com/posts/xiaoai-play-mesh-a2dp/

---

## Repository Structure

```text
xiaoai-play-mesh-a2dp/
├── xiaoai-connect.cmd            # [Core] Single-file zero-dependency daily reconnect script (no Python, no Admin)
├── diagnostics/                  # [Advanced] Protocol diagnostics & automated BTVS/Wireshark capture suite
│   ├── run_diagnostics.cmd       #   Double-click launcher for diagnostics
│   ├── bt_a2dp_diagnostics.py    #   Stdlib-only Python diagnostic & automated capture runner
│   ├── setup_env.cmd             #   Dependency checker & winget installer helper (Python / Wireshark / BTP guide)
│   └── README.md                 #   Diagnostics suite guide
├── README.md                     # Chinese documentation
├── README_EN.md                  # English documentation
├── LICENSE                       # MIT License
└── .gitignore                    # Ignores device.conf, logs, and personal packet captures
```

---

## Quick Start

### Prerequisites
1. **Standard Pairing Cache (All Devices)**: Pair your target Bluetooth audio device with Windows in normal Bluetooth audio mode and verify playback once so Windows persists the Bluetooth Link Key and cached `0000110B` A2DP service (for XiaoAi speakers, verify the PC is saved on Windows and listed under "Paired Devices" in the Xiaomi Speaker app).
2. **XiaoAi Dual-Mode Boundary**: Reconnecting while Mesh Gateway is active only succeeds when the speaker is already in the anomalous state where BR/EDR `Page Scan` remains open; in clean Mesh mode, `diagnostics/` traces show `5.12s` `Page Timeout (0x04)`. Standard Bluetooth audio devices (or XiaoAi speakers in normal Bluetooth audio mode) reconnect reliably out of the box.

### Daily Usage (`xiaoai-connect.cmd`)
`xiaoai-connect.cmd` is a self-contained single file (Batch + inline PowerShell/C# calling native Windows Core Audio COM & Win32 APIs). It requires **no Python, no third-party libraries, and no administrator privileges**, writes **no log files**, and exits immediately without `pause`.

1. **Double-click `xiaoai-connect.cmd`**:
   - Automatically enumerates paired Bluetooth A2DP Sink audio endpoints on your PC.
   - If a single XiaoAi speaker is detected, it connects immediately.
   - If multiple Bluetooth audio devices exist, it displays a numbered selection prompt and optionally saves your chosen MAC to a local `device.conf` (git-ignored) for zero-interaction future runs.
   - **Connection strategy**: Primary **Route B** (`IMMDeviceEnumerator -> IDeviceTopology -> IKsControl::KsProperty`, async trigger + 200ms polling up to 6s, max 2 attempts), with automatic **Route A** (`CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY)`) fallback.
2. **CLI Options** (ideal for hotkeys, desktop shortcuts, or Task Scheduler on boot/wake):
   ```cmd
   :: Connect a specific Bluetooth MAC (works with any paired A2DP device; overrides device.conf)
   xiaoai-connect.cmd AA:BB:CC:DD:EE:FF

   :: Read-only list of all paired Bluetooth A2DP endpoints
   xiaoai-connect.cmd --list

   :: Read-only device discovery and state check (no Bluetooth command sent)
   xiaoai-connect.cmd --dry-run

   :: Disconnect active A2DP audio link (KSPROPERTY_ONESHOT_DISCONNECT)
   xiaoai-connect.cmd --disconnect
   ```
   - Exit codes: `0` = connected (or already connected), `1` = failed or device not found.

---

## Advanced: Diagnostics & Automated Wireshark Capture (`diagnostics/`)

For inspecting protocol handshakes, verifying whether a speaker is answering BR/EDR paging or returning `Page Timeout (0x04)`, or collecting HCI/L2CAP/AVDTP/AVRCP/SDP traces:

1. Run `diagnostics\setup_env.cmd` to check dependencies and optionally install Python 3 & Wireshark via `winget` (plus download instructions for Microsoft BTP `btvs.exe`).
2. Run `diagnostics\run_diagnostics.cmd` to test Route B / Route A with automated `btvs.exe -Mode Wireshark -Remote on` + `tshark.exe` capture and automatic offline signaling export (`!(bthci_evt.code == 0x13) and !(bthci_evt.code == 0x11)`). Capture-free mode (`[4]`) works without Wireshark, BTP, or admin privileges.

See [diagnostics/README.md](./diagnostics/README.md) for details.

---

## Known Limitations

1. **2.4 GHz Single-Antenna TDM**: The XiaoAi Speaker Play Enhanced Edition has modest hardware performance and shares a single 2.4 GHz radio via time-division multiplexing for Bluetooth Mesh scanning/relaying and A2DP audio streaming. **When many Mesh sub-devices are connected, event reporting is heavy, or 2.4 GHz interference is strong, audio jitter, stuttering, or delayed Mi Home sub-device status updates may occur**.
2. **Scope & Firmware**: This project exclusively uses documented Windows Core Audio and WDK Kernel Streaming interfaces without modifying system registry keys, Link Keys, or speaker firmware. Future official OTA firmware updates may alter L05C Bluetooth state-machine behavior.

---

## License

Licensed under the [MIT License](./LICENSE).
