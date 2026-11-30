# T2CAN · Waveshare ESP32-S3-CAN-2CH

只支持一块板：**Waveshare ESP32-S3-CAN-2CH / -2CH-U**（ESP32-S3R8，16 MB Flash + 8 MB OPI PSRAM）。

> **这个仓库是 AI 写的。** 从固件、引脚适配、网页面板、安装器到文档，全部由 AI 代理
> （OpenAI Codex）在维护者指令下自动生成、编译与发布，维护者做审阅和实车验证。
> 我们的目标是让这块板子上的 T2CAN 变成「一个人也能持续维护」的开源项目：
> 发现问题不用客气，直接开 issue，越具体越好（车型、接线、固件版本、现象、日志）。

固件基于上游 [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) v3.30.3
（commit `7463e08`），并入 [baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
的 0x331 免重启模块，再加 Waveshare 引脚支持、外部 Wi-Fi（STA）与几项稳定性改进。

> ⚠️ 仅用于台架测试、代码审阅与研究/教育。固件会直接向车辆控制器发送报文，
> **不要在任何公共道路或可能造成人身/财产风险的场合使用**。接线、配置与合规由使用者自行负责。

[中文完整教程](README.zh-CN.md) · [X179 接线](docs/WIRING_X179.md) · [0x331 免重启](NO_REBOOT.md) · [变更记录](docs/CHANGELOG.md)

## 界面预览

手机端即插即用，第一次进入先选车型和接线方式，之后就是正式面板：

| 首次配置 | 运行面板 | 设置 |
|---|---|---|
| ![选车与接线](docs/images/preview-setup.png) | ![运行面板](docs/images/preview-dashboard.png) | ![设置页](docs/images/preview-settings.png) |

桌面浏览器同样可用（截图来自演示页，数据为 mock）：

![桌面版](docs/images/preview-desktop.png)

不想先刷机也可以直接点开看：
[功能总览](https://halfbilt.github.io/t2can-waveshare-2ch/demo/) ·
[离线控制台](https://halfbilt.github.io/t2can-waveshare-2ch/demo/dashboard.html)

> **Wi-Fi 说明**：默认是「共存」——模块作为 STA 加入车机/家里/手机热点，手机连同一个热点，
> 两边各有外网，模块在有上行时关闭 DNS 劫持。设置里另有一个可选的「Wi-Fi 中继」开关
> （NAPT：手机留在模块热点、由模块转发），按 P4 项目 `p4_uplink.h` 的做法实现。
> 扫描用 40 ms 逐信道微切片，面板开着时后台也能找热点。详见
> [README.zh-CN.md](README.zh-CN.md#两种上网方式共存默认与中继可选)。
>
> **模块自发热点**：`T2CAN-XXXX`（按板子 MAC 生成，可在面板里改名）。出厂密码不写在
> 文档里，烧录页给的是通用值；自己的密码可以只编进本地固件。ESP32-S3 只有一个射频，
> 所以策略是 **AP 优先**：先起热点、记住上行信道，再按同一信道直连外部网络；
> 找外部热点用 40 ms 微切片，面板开着也不会把手机踢下线。详见 [README.zh-CN.md](README.zh-CN.md)。

## 一句话选型

| 项目 | 是否适合这块板 |
|---|---|
| 本仓库 | ✅ 只做 Waveshare 2CH，单一构建目标，带网页刷写 |
| `06066060606060/t2can-universal-unlock` | ⚠️ 功能最全，但没有 Waveshare 引脚支持，刷了不认这块板 |
| `baicyber/t2can-no-reboot` | ⚠️ 免重启逻辑的来源，但目标仍是 LilyGO T-2CAN |
| `zhangjunhou/t2can-waveshare-s3-can-2ch` | ❌ 把核心降到 2.0.17、重写了 BLE 安全、OTA 时 XL2515 未真正停总线 |
| `YemaoLuo/t2can-universal-unlock` PR #34 | ⚠️ 提供了 Waveshare 引脚，但没有免重启与 STA |
| `hypery11/flipper-tesla-fsd` | ❌ 是 Flipper Zero 配件，不是 T2CAN 固件；只借用了它的 OTA 回滚/门户思路 |

## 这块板子对到固件的哪个总线

| 板上端子 | 控制器 | 固件角色 | 引脚 |
|---|---|---|---|
| `CAN_1` | ESP32-S3 内置 TWAI（经隔离器） | **CAN B · Chassis 底盘** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20（MCP2515 兼容，16 MHz 晶振） | **CAN A · Body 车身** | CS=17, SCLK=21, MOSI=41, MISO=42 |

> 面板显示 `CAN A = BODY`、`CAN B = CHASSIS`，与丝印 `CAN_1` / `CAN_2` 顺序相反，这是正常的。

## 本仓库相对上游加了什么

1. **Waveshare 2CH 引脚**（`BOARD_WAVESHARE_S3_CAN_2CH`），唯一构建目标。
2. **0x331 补发免重启**（`tlssc_replay.h`），含缓存落盘修复与 UI 开关。
3. **外部 Wi-Fi（STA）**：模块可加入家里路由 / 车机热点 / 手机热点，热点本身永远保留。
4. **OTA 回滚**（`ota_rollback.h`）：新镜像必须活过 30 秒且启动走完 CAN + Web 才确认。
5. **热点自动弹出**（`captive_portal.h`）：连上模块热点后自动打开面板。
6. **web 任务卡顿可观测**：`/api/system` 增加 `webLoopMaxGapMs` 与分阶段耗时
   （`webStage*MaxMs`），能看出是 HTTP 发送、portal、Wi-Fi 还是调度空档。
7. **NAG 两道安全门**：AP 正在退出（DAS 8/9）或驾驶员真实扭矩 ≥ 2.5 Nm 时
   不注入，避免和车/人抢控制权；两个计数器在面板跳过统计里可见。

细节见 [CHANGELOG](docs/CHANGELOG.md)。

## 安装：从零到能用

整个过程只有 6 步，全程不拆车、不剪线：

### 1. 准备

| 需要 | 说明 |
|---|---|
| 板子 | Waveshare ESP32-S3-CAN-2CH 或 -2CH-U（本仓库只支持这一款） |
| 线 | USB-C **数据线**（很多线只能充电，认不到串口） |
| 浏览器 | Chrome 或 Edge（网页刷写依赖 Web Serial） |
| 接线件 | X179 连接器 `1042620-02-A` + 端子 `1099529-00-A`，或成品转接线束 |

### 2. 先看界面（可选）

[功能总览](https://halfbilt.github.io/t2can-waveshare-2ch/demo/) 是纯前端演示，
第一次进入会让你先选车型和接线方式，和真机第一次上电完全一致。

### 3. 网页刷写（推荐）

1. 打开 [在线安装器](https://halfbilt.github.io/t2can-waveshare-2ch/)（Chrome / Edge）。
2. USB-C 接板子，**按住 BOOT 再点 RST** 进入下载模式，然后松开 BOOT。
3. 安装器里点“连接”，选出现的串口（`COMx` / `cu.usbmodem*`）。
4. 选语言：中文版或英文版，二选一即可。
5. 点“安装”，等到 100%。中途不要拔线。
6. 装完自动重启，手机搜索 `T2CAN-XXXX` 热点并连上，面板会自动弹出。

### 4. 或线刷整片（网页刷写失败时）

```bash
esptool.py --chip esp32s3 -p <COM> write_flash 0x0 T2CAN-ws2ch-v3.30.3-ws2ch.8-zh.factory.bin
```

`<COM>` 换成设备管理器里的串口，macOS/Linux 用 `/dev/cu.*` 或 `/dev/ttyUSB*`。

### 5. 接线

按 [X179 接线](docs/WIRING_X179.md) 接，EAP 用途只需要 4 根：

| 信号 | X179 | 板上端子 |
|---|---:|---|
| Chassis CAN H | 13 | `CAN_1` H |
| Chassis CAN L | 14 | `CAN_1` L |
| Body CAN H | 9 | `CAN_2` H |
| Body CAN L | 10 | `CAN_2` L |

Party CAN（2/3）不接；`X179-1` 不是 12V，`X179-20` 不要接模块逻辑地；120 Ω 中继不装。

### 6. 第一次配置

1. 连 `T2CAN-XXXX` 热点，打开面板。
2. 选车型 → 选接线方式（Body + Chassis）→ 保存并重启。
3. 上车后确认面板显示 `CAN A LIVE BODY` / `CAN B LIVE CHASSIS`。
4. 需要外网就在“设置 → 无线连接”里填车机热点或家里 Wi-Fi，模块会记住。

### 以后升级

面板 → 固件更新 → 上传 `...-zh.app.bin`。新镜像必须活过 30 秒才会被确认，
起不来会自动回滚到上一版。

每个产物的 SHA-256 见 `dist/manifest.json`。

### 装不上时先看这里

| 现象 | 处理 |
|---|---|
| 安装器看不到串口 | 换一根数据线；按住 BOOT 再点 RST；Windows 装 CP210x/USB-JTAG 驱动 |
| 刷完一直重启 | 用整片 `factory.bin` 从 `0x0` 重刷，别只刷 app |
| 搜不到 `T2CAN-XXXX` | 等 10 秒；AP 自愈会重建一次。仍不行就 USB 重刷 |
| 面板能开但 CAN 不 LIVE | 检查 `CAN_1`/`CAN_2` 是否接反、终端电阻、X179 孔位 |
| 车机每轮都要重启才生效 | 确认 TLSSC Restore 已开，见 [0x331 免重启](NO_REBOOT.md) |

## 自己编译

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

或跑发布脚本（会做尺寸、`esptool image-info`、功能符号/字符串校验）：

```powershell
python tools/release.py --arduino-cli <arduino-cli.exe> --esptool <esptool.exe> --boot-app0 <core>/tools/partitions/boot_app0.bin
```

依赖：Arduino CLI 1.5+、`esp32:esp32@3.3.12`、`autowp-mcp2515@1.3.1`、Python 3 + `zopfli`。

## 来源与授权

- 上游：[06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock)（GPL-3.0）
- 免重启：[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare 支持：[YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- 硬件参考：[waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

保留上游 `LICENSE.txt` 与免责声明，整体仍以 GPL-3.0 分发。
