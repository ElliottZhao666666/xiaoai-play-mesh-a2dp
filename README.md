<h1 align="center">小爱音箱 Mesh 蓝牙双模快连</h1>

<p align="center">
  <b>中文</b> | <a href="./README_EN.md">English</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/OS-Windows%2010%20%2F%2011-0078D6?style=flat-square&logo=windows" alt="OS: Windows 10/11" />
  <img src="https://img.shields.io/badge/Daily%20Tool-Zero--Dependency%20.cmd-2EA44F?style=flat-square" alt="Zero-Dependency Single .cmd" />
  <img src="https://img.shields.io/badge/Privilege-No%20Admin%20Required-blue?style=flat-square" alt="No Admin Required" />
  <img src="https://img.shields.io/badge/Tested%20On-XiaoAi%20Play%20Enhanced%20(L05C)-FF6900?style=flat-square" alt="Tested On L05C" />
  <img src="https://img.shields.io/badge/License-MIT-lightgrey?style=flat-square" alt="License: MIT" />
</p>

零依赖、免管理员权限的 Windows 蓝牙 A2DP 静默重连工具与全自动 BTVS / Wireshark 抓包诊断套件。底层直接调用 Windows Core Audio `IKsControl::KsProperty`（`KSPROPSETID_BtAudio / KSPROPERTY_ONESHOT_RECONNECT`，附 `DeviceIoControl` 路线 A 兜底），绕过 Windows 11 蓝牙 UI 与主机侧 SDP 拦截——既用于小爱音箱 Play 增强版在「蓝牙 Mesh 网关 + A2DP 双模异常态」下的免重启快速回连，也可直接作为**通用 Windows 蓝牙 A2DP 静默重连小工具**使用。

> [!IMPORTANT]
> **已验证边界（音箱侧）**：目前仅在 **小米小爱音箱 Play 增强版（型号 L05C，恒玄 BES2300 SoC，固件 `1.68.2`）+ Windows 11** 环境下实测。  
> 在干净的蓝牙 Mesh 网关模式下（包括手动切模式后、拔电重启后、隔夜静置后），音箱会关闭 BR/EDR `Page Scan`，主机寻呼会在 `5.12s` 返回 `Page Timeout (0x04)`。双模并发依赖音箱进入「BLE Mesh 在线 + `Remote Name` 置空 + BR/EDR `Page Scan` 与 `AVDTP` 监听漏关」的异常固件态；由于 L05C 为闭源 RTOS 且无 SSH/ADB，目前尚未定位出 100% 稳定的音箱侧触发入口，欢迎同款音箱用户在 [Issues](../../issues) 中补充线索。

---

## 研究结论与双层机制

通过 Windows 日志取证、多轮正反对照实验与 HCI/L2CAP 抓包，完整定位了双模并发背后的两层独立机制：

1. **音箱侧（固件异常态边界）**：
   - 正常情况下，L05C（恒玄 BES2300 SoC，固件 `1.68.2`）在蓝牙音频与蓝牙 Mesh 网关间切换时会执行清场或重启；处于干净 Mesh 网关模式时，BR/EDR `Page Scan` 被彻底关闭，主机发出的 `HCI Create Connection (0x0405)` 会在标准 `5.12s`（`0x2000 slots`）后返回 `Page Timeout (0x04)`。
   - 当音箱进入「BLE Mesh 在线 + BR/EDR `Remote Name` 置空 + BR/EDR `Page Scan` 与 `AVDTP (PSM 0x0019)` 监听漏关」的异常固件态后，只要音箱不重启、不在 App 中重切模式，即可持续接受主机侧直连并在 PC 端反复断连回连。
2. **Windows 侧（本工具的真实能力）**：
   - 音箱处于上述异常态时，Windows 11 快捷设置与系统设置会因 `Remote Name` 置空直接拦截连接（“此项不起作用”）。
   - 本仓库脚本通过 `IMMDeviceEnumerator -> IDeviceTopology -> IKsControl::KsProperty` 下发 `KSPROPSETID_BtAudio / KSPROPERTY_ONESHOT_RECONNECT`（免管理员权限，失败时自动切换 `CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY)` 路线 A 兜底），绕过 Windows 11 蓝牙 UI 与主机侧 SDP 查询，约 `1.2–4.4s` 拉起完整 A2DP SBC 立体声音频与 AVRCP 播放控制。
   - **通用场景可用**：即使不涉及小爱音箱，根目录 `xiaoai-connect.cmd` 也可直接作为**零依赖、免管理员权限的通用 Windows 蓝牙 A2DP 静默重连小工具**（支持命令行传入任意已配对耳机/音箱 MAC），`diagnostics/` 则提供完整的全自动 BTVS + `tshark` 抓包诊断套件。

> 完整底层原理解析、系统日志追踪、正反对照实验与 Wireshark 抓包实录见博客文章：https://www.ybjun.com/posts/xiaoai-play-mesh-a2dp/

---

## 仓库结构

```text
xiaoai-play-mesh-a2dp/
├── xiaoai-connect.cmd            # 【核心】单文件零依赖日常一键重连脚本（免 Python、免管理员、双击即用）
├── diagnostics/                  # 【进阶】协议诊断与全自动 BTVS/Wireshark 抓包验证套件
│   ├── run_diagnostics.cmd       #   诊断套件双击入口
│   ├── bt_a2dp_diagnostics.py    #   纯 Python 标准库双路线诊断与自动化抓包主程序
│   ├── setup_env.cmd             #   环境检查与 winget 一键补齐依赖助手（Python / Wireshark / BTP 指引）
│   └── README.md                 #   诊断套件详细说明
├── README.md                     # 中文文档
├── README_EN.md                  # English Documentation
├── LICENSE                       # MIT 开源协议
└── .gitignore                    # 自动忽略 device.conf、日志与个人抓包文件
```

---

## 快速上手（日常一键连接）

### 前置条件
1. **常规配对缓存（通用前置）**：在正常蓝牙音频模式下让电脑与目标蓝牙设备完成一次配对并正常出声，使 Windows 持久化保存 Link Key 与 `0000110B` A2DP 服务缓存（小爱音箱需确保电脑已保存连接，且小米音箱 App「已配对的设备」中出现电脑）。
2. **小爱音箱双模并发边界**：仅当音箱已处于「BLE Mesh 在线且 BR/EDR `Page Scan` 漏关」的异常固件态时，脚本可在 Mesh 模式下直接拉起 A2DP；若音箱处于干净 Mesh 模式，抓包将看到 `5.12s` `Page Timeout (0x04)`。常规蓝牙音频设备（或处于蓝牙音频模式的小爱音箱）可直接稳定重连。

### 日常使用 `xiaoai-connect.cmd`
本脚本为单文件自包含实现（Batch + 内联 PowerShell/C# 调用 Windows 原生 COM/Win32 API），**无需安装 Python 或任何第三方组件，普通用户权限即可运行，不写日志，执行结束自动退出（不 `pause`）**。

1. **直接双击 `xiaoai-connect.cmd`**（推荐）：
   - 脚本会自动枚举本机已配对的蓝牙 A2DP 音频端点：
     - 若唯一识别到小爱音箱，直接开始连接；
     - 若存在多个蓝牙音频设备且无法唯一确定，会列出编号菜单供选择，并询问是否将 MAC 保存至同目录 `device.conf`（已加入 `.gitignore`），保存后下次双击即可全自动免交互直连。
   - **连接策略**：优先走 **路线 B**（Core Audio `IMMDeviceEnumerator -> IDeviceTopology -> IKsControl::KsProperty`），单次异步触发后每 200ms 轮询端点状态最长 6 秒（最多 2 次）；若路线 B 失败或超时，自动切换 **路线 A**（`CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY)`）兜底。
2. **命令行参数用法**（适合绑定快捷键、计划任务或开机/休眠唤醒触发器）：
   ```cmd
   :: 直接指定目标 MAC（支持任意已配对蓝牙 A2DP 设备，优先级最高）
   xiaoai-connect.cmd AA:BB:CC:DD:EE:FF

   :: 仅列出本机所有已配对的蓝牙 A2DP 音频端点（纯只读）
   xiaoai-connect.cmd --list

   :: 仅测试设备发现与当前状态检查，不触发连接（纯只读）
   xiaoai-connect.cmd --dry-run

   :: 主动断开当前蓝牙音频连接 (KSPROPERTY_ONESHOT_DISCONNECT)
   xiaoai-connect.cmd --disconnect
   ```
   - 退出码规范：`0` = 连接成功或已处于连接态；`1` = 连接失败或未找到目标设备。

---

## 进阶：协议诊断与自动化 Wireshark 抓包 (`diagnostics/`)

如果你想复现协议栈握手、排查音箱端是否处于 `Page Timeout (0x04)` 态，或采集自己的 HCI/L2CAP/AVDTP/AVRCP/SDP 抓包：

1. 运行 `diagnostics\setup_env.cmd` 检查并按需通过 `winget` 安装 Python 3 / Wireshark（以及查看 Microsoft BTP `btvs.exe` 官方下载指引）。
2. 双击 `diagnostics\run_diagnostics.cmd`：
   - 支持全自动拉起 `btvs.exe -Mode Wireshark -Remote on` + `tshark.exe` 录制 `capture.pcapng`，并自动离线导出完整去噪信令 `capture_signaling.txt`（过滤噪声 `0x13`/`0x11`、完整保留 L2CAP/AVDTP/AVRCP/SDP）；
   - 如未安装抓包工具，可直接选 `[4] 不抓包纯测试`（免管理员权限）。

详见 [diagnostics/README.md](./diagnostics/README.md)。

---

## 已知限制与说明

1. **2.4GHz 单天线时分复用（TDM）影响**：小爱音箱 Play 增强版性能较弱，同时承载蓝牙 Mesh 扫描/转发与 A2DP 音频流时射频芯片需分时复用，**在 Mesh 子设备连接过多、事件上报密集或 2.4GHz 干扰较强的环境下，可能出现音频抖动、卡顿或米家蓝牙子设备状态上报延迟**。
2. **固件与接口说明**：本项目仅调用 Windows 公开 Core Audio 与 WDK Kernel Streaming 接口，不修改系统注册表、不破坏配对密钥、不逆向或修改音箱固件；后续官方 OTA 固件更新可能改变 L05C 蓝牙状态机行为。

---

## License

本项目采用 [MIT License](./LICENSE) 开源。
