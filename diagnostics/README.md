# 诊断与全自动蓝牙抓包套件 (`diagnostics/`)

本目录面向希望复现验证、分析蓝牙协议握手过程或调试适配新设备的开发者与进阶用户。若仅需日常一键连接音箱，请直接使用仓库根目录零依赖的 `xiaoai-connect.cmd`。

## 文件清单
- `run_diagnostics.cmd`：双击启动入口（自动定位 Python 3 并运行主程序）。
- `bt_a2dp_diagnostics.py`：纯 Python 标准库诊断与自动化抓包主程序（零第三方依赖）。
- `setup_env.cmd`：依赖自检与 `winget` 一键补全助手（自动检测并可选安装 Python 3 与 Wireshark，同时提供 Microsoft BTP 安装指引）。

## 核心能力
- **自动设备发现**：只读枚举本机已配对的蓝牙 A2DP 渲染端点，支持按编号选择、手动输入 MAC 或读取 `device.conf`。
- **双路线对比验证**：支持单独或顺序测试路线 B（Core Audio `IKsControl`）与路线 A（Win32 `IOCTL_KS_PROPERTY`），记录毫秒级 `HRESULT` / Win32 错误码、异步轮询耗时与系统事件增量（`Audio/Operational Event 65`、`DeviceSetupManager`、`Kernel-PnP`）。
- **全自动 BTVS + Wireshark 抓包**：
  - 自动以 `-Mode Wireshark -Remote on -Port 24352` 启动 `btvs.exe`（避免弹出 Wireshark GUI 抢占端口），挂载 `tshark.exe` 录制 `capture.pcapng` 并在测试后优雅退出、检查零残留进程。
  - 自动使用 `!(bthci_evt.code == 0x13) and !(bthci_evt.code == 0x11)` 离线导出 `capture_signaling.txt`，完整保留 HCI / L2CAP / AVDTP / AVCTP / AVRCP / SDP 关键帧。
- **无抓包降级模式**：若本机未安装 Wireshark 或 BTP，可直接选用菜单 `[4] 不抓包纯测试`（免管理员权限）。

## 隐私提示
所有抓包与诊断日志默认输出至 `diagnostics/logs/<timestamp>/`（已加入 `.gitignore`）。如需将日志发至 Issue 讨论，请务必先对个人蓝牙 MAC 地址做脱敏处理。
