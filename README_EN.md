# xiaoai-play-mesh-a2dp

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

A zero-dependency, non-admin Windows utility that programmatically reconnects a **Xiaomi XiaoAi Speaker** operating in **Bluetooth Mesh Gateway mode** as a **Bluetooth A2DP stereo audio sink**, enabling simultaneous Bluetooth Mesh Gateway + PC audio playback without rebooting.

> [!IMPORTANT]
> **Supported Scope & Tested Environment**: **Currently verified ONLY on Xiaomi XiaoAi Speaker Play Enhanced Edition (Model L05C) + Windows 11.**  
> Other XiaoAi speaker models or dual-mode Bluetooth speakers have not been tested yet. Community compatibility reports via [Issues](../../issues) are very welcome!

---

## Background

When **Bluetooth Mesh Gateway** mode is enabled in the Mi Home app, the Xiaomi XiaoAi Speaker disconnects active audio links and makes Mesh Gateway and Bluetooth Speaker modes appear mutually exclusive. Clicking "Connect" in Windows 11 Quick Settings or Settings fails immediately ("That didn't work") due to UI/WinRT-layer reachability and empty-name checks.

Through Windows stack forensics and HCI/L2CAP packet captures, we found that while the speaker returns an empty BR/EDR `Remote Name` in Mesh Gateway mode, its underlying baseband and `AVDTP (PSM 0x0019)` listener remain open. By invoking Windows' native Core Audio / Kernel Streaming property (`KSPROPSETID_BtAudio` -> `KSPROPERTY_ONESHOT_RECONNECT`), this tool bypasses the Windows UI and host-side SDP discovery, establishing full A2DP SBC stereo audio + AVRCP playback sync in ~1.7–4.4 seconds while keeping the Bluetooth Mesh Gateway online.

> For the full technical deep-dive and Wireshark packet analysis, see the blog post: https://www.ybjun.com/posts/***

---

## Repository Structure

```text
xiaoai-play-mesh-a2dp/
├── xiaoai-connect.cmd            # [Core] Single-file zero-dependency daily reconnect script (no Python, no Admin)
├── diagnostics/                  # [Advanced] Sanitized diagnostics & automated BTVS/Wireshark capture suite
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

### Prerequisites (One-Time Setup)
1. Temporarily switch your XiaoAi speaker to normal Bluetooth audio mode in the Mi Home app, pair it with your Windows PC, and verify normal audio playback (this persists the Bluetooth Link Key and cached `0000110B` A2DP service in Windows).
2. Re-enable **Bluetooth Mesh Gateway** mode in the Mi Home app.

### Daily Usage (`xiaoai-connect.cmd`)
`xiaoai-connect.cmd` is a self-contained single file (Batch + inline PowerShell/C# calling native Windows Core Audio COM & Win32 APIs). It requires **no Python, no third-party libraries, and no administrator privileges**, writes **no log files**, and exits immediately without `pause`.

1. **Double-click `xiaoai-connect.cmd`**:
   - Automatically enumerates paired Bluetooth A2DP Sink audio endpoints on your PC.
   - If a single XiaoAi speaker is detected, it connects immediately.
   - If multiple Bluetooth audio devices exist, it displays a numbered selection prompt and optionally saves your chosen MAC to a local `device.conf` (git-ignored) for zero-interaction future runs.
   - **Connection strategy**: Primary **Route B** (`IMMDeviceEnumerator -> IDeviceTopology -> IKsControl::KsProperty`, async trigger + 200ms polling up to 6s, max 2 attempts), with automatic **Route A** (`CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY)`) fallback.
2. **CLI Options** (ideal for hotkeys, desktop shortcuts, or Task Scheduler on boot/wake):
   ```cmd
   :: Connect a specific Bluetooth MAC (overrides device.conf and auto-discovery)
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

For users who want to inspect protocol handshakes, test other speaker models, or collect HCI/L2CAP/AVDTP/AVRCP/SDP traces:

1. Run `diagnostics\setup_env.cmd` to check dependencies and optionally install Python 3 & Wireshark via `winget` (plus download instructions for Microsoft BTP `btvs.exe`).
2. Run `diagnostics\run_diagnostics.cmd` to test Route B / Route A with automated `btvs.exe -Mode Wireshark -Remote on` + `tshark.exe` capture and automatic offline signaling export (`!(bthci_evt.code == 0x13) and !(bthci_evt.code == 0x11)`). Capture-free mode (`[4]`) works without Wireshark, BTP, or admin privileges.

---

## Caveats & Disclaimer

1. **2.4 GHz Single-Antenna TDM**: Running Bluetooth Mesh scanning/relaying concurrently with A2DP audio over a single 2.4 GHz radio uses time-division multiplexing; heavy Mesh activity or RF congestion may occasionally cause brief audio jitter or slight latency in Mi Home sub-device updates.
2. **Firmware Changes**: This behavior relies on the speaker firmware leaving its BR/EDR AVDTP listener active while in Mesh Gateway mode. Future official OTA firmware updates could change this behavior.
3. **Disclaimer**: This project exclusively uses documented Windows Core Audio and WDK Kernel Streaming interfaces without modifying system registry keys, Link Keys, or speaker firmware. Provided as-is for educational and Bluetooth protocol research purposes.

---

## License

Licensed under the [MIT License](./LICENSE).
