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

无需重启电脑、无需管理员权限、无需安装任何第三方运行库，在 Windows 上一键拉起处于 **蓝牙 Mesh 网关模式** 的小米小爱音箱的 **A2DP 蓝牙立体声音乐连接**，实现「蓝牙 Mesh 网关 + 电脑蓝牙音箱」双模并发。

> [!IMPORTANT]
> **支持范围与测试边界**：**目前仅在小米小爱音箱 Play 增强版（型号 L05C，固件 1.68.2）+ Windows 11 环境下测试成功。**  
> 其他型号小爱音箱、蓝牙 Mesh 网关或双模蓝牙音频设备尚未验证，欢迎社区通过 [Issues](../../issues) 反馈你的设备型号与适配结果！

---

## 背景与痛点

在米家 App 中开启小爱音箱 Play 增强版的 **蓝牙 Mesh 网关** 功能后，音箱会主动断开并隐藏正常的蓝牙音频连接，使「蓝牙 Mesh 网关」与「蓝牙音箱」表现为互斥状态。此时在 Windows 快捷设置或系统设置中点击连接，系统 UI 会因高层蓝牙设备失名与可达性校验直接拦截报错（“此项不起作用”）。

通过协议栈取证与射频抓包发现：音箱在 Mesh 网关模式下虽将 BR/EDR `Remote Name` 置空，**但底层基带与 `AVDTP (PSM 0x0019)` 监听并未彻底关闭**。本项目直接调用 Windows 原生 Core Audio / Kernel Streaming 接口（`KSPROPSETID_BtAudio` -> `KSPROPERTY_ONESHOT_RECONNECT`），绕过 UI 拦截与主机侧 SDP 查询，约 1.7–4.4 秒即可拉起完整的 A2DP SBC 立体声音频与 AVRCP 播放控制，同时保持米家蓝牙 Mesh 网关在线。

> 详细底层原理解析、系统日志追踪与 Wireshark 抓包实录见博客文章：https://www.ybjun.com/posts/***

---

## 仓库结构

```text
xiaoai-play-mesh-a2dp/
├── xiaoai-connect.cmd            # 【核心】单文件零依赖日常一键强连脚本（免 Python、免管理员、双击即用）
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

### 前置条件（仅首次需要）
1. 在小米音箱 App 中临时关闭小爱音箱的蓝牙 Mesh 网关，打开正常蓝牙模式，让电脑与音箱完成一次常规蓝牙音频配对并正常出声（使 Windows 持久化保存 Link Key 与 `0000110B` A2DP 服务缓存）。确保电脑已经保存小爱音箱连接，小爱音箱 App 中“已配对的设备”也出现电脑。
2. 在小米音箱 App 中重新开启音箱的 **蓝牙 Mesh 网关** 模式。

### 日常使用 `xiaoai-connect.cmd`
本脚本为单文件自包含实现（Batch + 内联 PowerShell/C# 调用 Windows 原生 COM/Win32 API），**无需安装 Python 或任何第三方组件，普通用户权限即可运行，不写日志，执行结束自动退出（不 `pause`）**。

1. **直接双击 `xiaoai-connect.cmd`**（推荐）：
   - 脚本会自动枚举本机已配对的蓝牙 A2DP 音频端点：
     - 若唯一识别到小爱音箱，直接开始连接；
     - 若存在多个蓝牙音频设备且无法唯一确定，会列出编号菜单供选择，并询问是否将 MAC 保存至同目录 `device.conf`（已加入 `.gitignore`），保存后下次双击即可全自动免交互直连。
   - **连接策略**：优先走 **路线 B**（Core Audio `IMMDeviceEnumerator -> IDeviceTopology -> IKsControl::KsProperty`），单次异步触发后每 200ms 轮询端点状态最长 6 秒（最多 2 次）；若路线 B 失败或超时，自动切换 **路线 A**（`CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY)`）兜底。
2. **命令行参数用法**（适合绑定快捷键、计划任务或开机/休眠唤醒触发器）：
   ```cmd
   :: 直接指定目标 MAC（优先级最高）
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

如果你想复现协议栈握手、为其他型号设备排查兼容性，或采集自己的 HCI/L2CAP/AVDTP/AVRCP/SDP 抓包：

1. 运行 `diagnostics\setup_env.cmd` 检查并按需通过 `winget` 安装 Python 3 / Wireshark（以及查看 Microsoft BTP `btvs.exe` 官方下载指引）。
2. 双击 `diagnostics\run_diagnostics.cmd`：
   - 支持全自动拉起 `btvs.exe -Mode Wireshark -Remote on` + `tshark.exe` 录制 `capture.pcapng`，并自动离线导出完整去噪信令 `capture_signaling.txt`（过滤噪声 `0x13`/`0x11`、完整保留 L2CAP/AVDTP/AVRCP/SDP）；
   - 如未安装抓包工具，可直接选 `[4] 不抓包纯测试`（免管理员权限）。

详见 [diagnostics/README.md](./diagnostics/README.md)。

---

## 注意事项与免责声明

1. **2.4GHz 单天线时分复用（TDM）影响**：小爱音箱 Play 增强版性能较弱，在同时承载蓝牙 Mesh 扫描/转发与 A2DP 音频流时，射频芯片需进行分时复用，所以**在 Mesh 子设备连接过多、事件上报密集时或在 2.4GHz 干扰较强的环境下，可能出现音频抖动、卡顿或米家蓝牙子设备状态上报延迟**。
2. **固件变更风险**：本机制依赖音箱当前固件 (1.68.2) 在 Mesh 网关模式下未关闭底层 BR/EDR AVDTP 监听的行为；未来官方 OTA 固件更新可能调整该行为导致方法失效。
3. **免责声明**：本项目仅调用 Windows 公开 Core Audio 与 WDK Kernel Streaming 接口，不修改系统注册表、不破坏配对密钥、不逆向破解音箱固件；仅供个人学习、研究与蓝牙协议栈探索使用，由此产生的任何设备兼容性问题或使用风险由使用者自行承担。

---

## License

本项目采用 [MIT License](./LICENSE) 开源。
