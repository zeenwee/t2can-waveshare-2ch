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
> **不要在任何公共道路或可能造成人身/财产风险的场合使用**。接线、配置与合规由使用者自行负责，
> 完整条款见 [免责声明与使用边界](#免责声明与使用边界)。

[中文完整教程](README.zh-CN.md) · [工作原理](#工作原理) · [X179 接线](docs/WIRING_X179.md) · [0x331 免重启](NO_REBOOT.md) · [变更记录](docs/CHANGELOG.md)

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

## 工作原理

这一节把固件的逻辑关系一次讲完：两条 CAN 各自负责什么、五个任务怎么分工、每个功能落在
哪条总线的哪一帧上，以及"旁路改写"具体是怎么做的。下面的图都是 Mermaid，GitHub 直接渲染，
不依赖任何图片文件。

### 1. 全景：两条总线，一个决策层

```mermaid
flowchart LR
  subgraph CAR["车辆侧"]
    CH["Chassis 底盘 CAN<br/>X179-13 / 14"]
    BD["Body 车身 CAN<br/>X179-9 / 10"]
    PT["Party CAN<br/>X179-2 / 3"]
  end

  subgraph BOARD["Waveshare ESP32-S3-CAN-2CH / -2CH-U"]
    TR1["隔离收发器 1"]
    TR2["隔离收发器 2"]
    TWAI["ESP32-S3 内置 TWAI<br/>TX 15 / RX 16"]
    XL["XL2515QF20<br/>CS 17 SCLK 21 MOSI 41 MISO 42"]
    S3["ESP32-S3R8<br/>16MB Flash / 8MB OPI PSRAM"]
  end

  CH <-->|"CAN_1 端子"| TR1
  TR1 <--> TWAI
  TWAI <--> S3
  BD <-->|"CAN_2 端子"| TR2
  PT <-->|"CAN_2 端子"| TR2
  TR2 <--> XL
  XL <-->|"SPI"| S3
```

- **物理层**：`CAN_1` 只走 TWAI，`CAN_2` 只走 XL2515。两路各有独立的收发器和缓冲区，
  一路 bus-off 不会拖死另一路。
- **角色层**：固件把 `CAN_1` 叫 **CAN B**、`CAN_2` 叫 **CAN A**。`CAN_2` 上接的是
  Body 还是 Party，由"车型 + 接线方式"决定（见下表），同一个端子可以承担两种角色。
- **决策层**：所有判断都在 `vehicle_logic.h` 和各 `*_pure.h` 纯函数里完成；任务本身只管
  收帧、把帧喂给决策、再把决策产生的帧发回去。
- **出口唯一**：任何一帧要上线，都要经过 `can_core.h` 里的 `canTxBarrierMutex`，
  没有第二条绕过去的路径。

### 2. 五种车型拓扑

| 车型（面板选项） | CAN A（`CAN_2`） | CAN B（`CAN_1`） | 说明 |
|---|---|---|---|
| Model Y L | **Party** | **VH / Chassis** | 双总线拆分：`0x24A` 在 A、`0x249` 在 B |
| Model S/X MCU2 HW3 | **Party** | **VH / Chassis** | 帧号整体不同（`0x045`、`0x218`、`0x3E8`） |
| Model Y Juniper / Legacy | Body | Chassis | 常规 3/Y 两总线 |
| Model 3 Highland / Legacy | Body | Chassis | 同上；Highland 无拨杆，走 `0x3C2` |

同一车型还可以选 **Body + Chassis** 或 **Party + Chassis** 两种接线，决定 `CAN_2`
接车身还是接 Party。常规 3/Y 只有两路 CAN，所以 **Advanced EAP 与扭矩 NAG 互斥**：
EAP 要 Body，扭矩 NAG 要 Party。

### 3. 任务分工：谁在什么核上跑

```mermaid
flowchart TB
  subgraph C1["Core 1 · 实时路径"]
    A["canA · 优先级 5<br/>canTaskMcp"]
    B["canB · 优先级 4<br/>canTaskTwai"]
  end
  subgraph C0["Core 0 · 服务路径"]
    SUP["canSup · 优先级 3<br/>只做恢复，不做业务"]
    WEB["web · 优先级 1<br/>HTTP / Wi-Fi / OTA"]
    BLE["s3xyMap · 优先级 1<br/>BLE 遥控转 CAN"]
  end

  A -->|"RX 帧"| LOGIC["决策层<br/>vehicle_logic.h + *_pure.h"]
  B -->|"RX 帧"| LOGIC
  LOGIC -->|"TX 请求"| BAR["canTxBarrierMutex<br/>epoch + fresh mask"]
  BAR --> A
  BAR --> B
  WEB -->|"保存配置 / 改开关"| LOGIC
  BLE -->|"按键事件"| LOGIC
  A -.->|"心跳"| SUP
  B -.->|"心跳"| SUP
```

| 任务 | 栈 | 优先级 | 核 | 职责 |
|---|---:|---:|---:|---|
| `canTaskMcp`（CAN A） | 8192 | **5** | 1 | 收 XL2515、跑 Party/Body 分支、发 CAN A |
| `canTaskTwai`（CAN B） | 8192 | 4 | 1 | 收 TWAI、跑 0x3FD/R79 快路径、发 CAN B |
| `canSupervisorTask` | 6144 | 3 | 0 | 心跳、bus-off、休眠唤醒、子系统重启 |
| `webTask` | 8192 | 1 | 0 | 面板、API、Wi-Fi、OTA、NVS 落盘 |
| `s3xyMapperTask` | 8192 | 1 | 0 | S3XY 蓝牙按键映射（关闭时不启动） |

两个 CAN 任务优先级分别是 5 和 4，且都在 core 1：收帧永远先于网页和 BLE。
`webTask` 即使在生成大 JSON 或做 OTA，也抢不到 CAN 的 CPU。

### 4. CAN A（`CAN_2` · XL2515）每帧怎么走

```mermaid
flowchart TB
  S["canTaskMcp 循环"] --> M{"停止或维护中?"}
  M -->|"是"| Q["QUIESCE：置位后挂起 5ms"] --> S
  M -->|"否"| R["预取一批帧<br/>上限 32 帧 / 轮"]
  R --> F["逐帧预处理<br/>预热采样 · 抓包 · USB 旁路"]
  F --> G{"11 位标准数据帧?"}
  G -->|"否"| R
  G -->|"是"| H["canTxMarkFresh(PARTY)<br/>给本路打新鲜标记"]
  H --> P{"当前 CAN A 角色"}
  P -->|"Party"| PP["NAG 扭矩 · 0x293 ALC · 0x331<br/>0x3EE/0x3E8 · 0x24A 转向意图"]
  P -->|"Body"| PB["0x334 踏板 · 0x249 拨杆<br/>0x3C2 车窗 · 0x102 开门 · 0x39B"]
  PP --> T["发送：canTxMcpSend*<br/>同一把屏障锁"]
  PB --> T
  T --> ST["1Hz 自检<br/>清 RX 溢出 · bus-off 走 SPI 复位"]
```

要点：

- **先标记新鲜，再做业务**：`canTxMarkFresh(CAN_TX_FRESH_PARTY)` 只表示"这一路在本轮
  恢复周期内确实收到过帧"，是所有发送闸门的入场券。
- **单帧不阻塞原帧**：处理一帧只读不改总线，需要改写时另外发一帧，原帧照常被控制器收到。
- **溢出必须清**：XL2515 的 RX0/RX1 溢出标志如果不清，接收缓冲区会永久卡死，表现就是
  "NAG 忽然不动了"。所以 1 Hz 自检里无条件清标志。
- **没有复位脚**：这块板的 XL2515 没把 RST 接到 GPIO，`MCP2515_RST = -1`，所有复位都走
  SPI 命令；INT 也没用，驱动轮询状态寄存器。

### 5. CAN B（`CAN_1` · TWAI）每帧怎么走

```mermaid
flowchart TB
  S["canTaskTwai 循环"] --> AL["先处理 TWAI 告警<br/>TX 完成 / bus-off / 错误"]
  AL --> RX["收一帧"]
  RX --> FAST["0x3FD mux1 快路径<br/>模板缓存 + R79 判定"]
  FAST --> PRE["预热采样 · 抓包 · 新鲜标记"]
  PRE --> SW{"按帧号分派"}
  SW -->|"0x293 / 0x334 / 0x249 / 0x3C2 / 0x102"| YL["车身与操控叠加<br/>部分仅 YL"]
  SW -->|"0x24A"| AB["转向意图<br/>evaluateAutoBlinker"]
  SW -->|"0x118 / 0x186 / 0x399"| DAS["DAS 与 Summon 状态<br/>只读锁存"]
  SW -->|"0x331"| TR["TLSSC Restore<br/>缓存补发载荷"]
  SW -->|"0x238 / 0x7FF"| CO["国家/地区<br/>跟随源总线回写"]
  SW -->|"0x3F8"| ULC["0x3F8 唯一合成器<br/>ALC / ULC / 免确认"]
  SW -->|"0x3FD mux0/1/2"| T3["巡航位 · R79<br/>FSD 实验"]
  YL --> SV["服务段"]
  AB --> SV
  DAS --> SV
  TR --> SV
  CO --> SV
  ULC --> SV
  T3 --> SV
  SV --> SEQ["tlsNrTick 优先 → Summon → 车窗<br/>→ 预热 → R79 → 持续 AP<br/>→ 抓包 → 转向灯 tick"]
```

要点：

- **0x3FD 走快路径**：R79 的判定放在 `millis()`、抓包、常规解码之前，因为它对时序最敏感。
- **`tlsNrTick()` 排第一**：0x331 免重启补发要先拿到锁、先入队，保证车机启动读配置的那一刻
  总线上已经有改好的帧。
- **只处理标准帧**：扩展帧和远程帧一律不进特斯拉解码器，避免同号别名。
- **状态机在服务段**：TWAI 状态每秒查一次，`BUS_OFF` 主动 `twai_initiate_recovery()`，
  `STOPPED` 直接重启驱动，否则 bus-off 之后这一路会永远静音。

### 6. 功能地图：每个功能用哪路 CAN

| 功能 | 用哪路 CAN | 关键帧 | 方向 | 生效条件 | 实现位置 |
|---|---|---|---|---|---|
| R79 / Summon 解锁 | B | `0x3FD` mux1 | 收→改→发 | 默认开；必须先见到真实原厂模板；手动 D/R 会暂停 | `r79_*_pure.h` |
| TLSSC Restore | YL、S/X：**A**；标准 3/Y：**B** | `0x331` | 收→改→发 | 被封车辆 + TLSSC Restore 打开 | `doInjectTlsscRestore` |
| 0x331 免重启补发 | B（仅 Body+Chassis 拓扑） | `0x331` | 主动发 | 上面两项都开、CAN B 是 Chassis、NVS 里已有缓存 | `tlssc_replay.h` |
| TLSSC 巡航位 | B | `0x3FD` mux0 bit38/39 | 收→改→发 | AP 激活时置位，退出时补一帧清除 | `injectTLSSC` |
| NAG 扭矩法 | A（Party） | `0x370`、`0x257`、`0x399` | 收→改→发 | 必须 Party + Chassis 接线 | `nag_human_v1..v4_pure.h` |
| NAG TSL9 / ISA | YL：A `0x399`；Legacy 3/Y：A `0x39B`；标准：B `0x399` | `0x399` / `0x39B` | 收→改→发 | DAS 状态新鲜 + 两道安全门 | `tsl9_hands_on_0x399_pure.h` |
| 自动转向灯 | YL：读 A `0x24A`、写 B `0x249`；标准：A Body `0x249` | `0x24A` / `0x249` | 收→发 | 先有真实 `0x249` 模板；NOA 门控 | `auto_blinker_pure.h` |
| ALC `0x293`（LAB） | A 与 B 都监听 | `0x293` | 收→改→发 | LAB 开 + AP 激活；叠加回原总线 | `auto_lane_change_enable_pure.h` |
| ALC / ULC | B（Model S：A `0x3E8`） | `0x3F8` | 收→改→发 | 唯一生产合成器；不满足就退回 AUTOSTEER | `ulc_compositor_pure.h` |
| 持续 AP | B + 手势总线 | `0x399`、`0x3C2` | 锁存 | 锁存最后有效状态，不周期刷帧 | `continuous_ap_*` |
| 国家/地区覆盖 | A/B 跟随源总线 | `0x238`、`0x7FF` | 收→回写 | 只在 R79 运行时生效；STOCK 即不改 | `country_override_pure.h` |
| 电池预热 | 读双总线，写按车型 | 读 `0x201/0x3A1/0x321/0x241` 等，写 `0x082`/`0x347` | 读 + 发 | 需要 Vehicle/Body 总线 | `preheat_pure.h` |
| 踏板模式 `0x334` | YL：B；标准：A Body | `0x334` | 收→改→发 | 必须忽略 Chassis 上碰巧同号的帧 | `pedal_map_session_pure.h` |
| 驾驶员车窗 LAB | B | `0x3C2` | 收→发 | 仅 YL | `driver_window_lab_pure.h` |
| 视觉限速 | B | `0x3FD` mux1 | 收→改→发 | 先有原厂模板 | `vision_speed_control_pure.h` |
| Summon 监视 | B | `0x118`（回退 `0x186`） | 只读 | 常开，只做状态与优先级 | `summon_state_pure.h` |
| S3XY 蓝牙 | 无（转 CAN） | 生成 `0x249` / `0x3C2` 请求 | BLE→CAN | core 0 独立任务 | `s3xy_ble.h` |
| 抓包 / 诊断 | A + B | 全帧 | 只读 | USB 旁路、LAB 抓包 | `can_usb_logger*`、`can_research_capture*` |

### 7. 一帧是怎么被改写的

```mermaid
sequenceDiagram
  participant V as 车辆控制器
  participant BUS as 总线
  participant T as T2CAN
  V->>BUS: 发出原厂帧（例 0x3FD mux1）
  BUS->>T: 收帧
  T->>T: 判新鲜度 / epoch / 模板
  T->>T: 只改目标位，重算校验和与计数器
  T-->>BUS: 同 ID 再发一帧（原帧不阻断）
  BUS->>V: 控制器收到两帧，以后到的那帧为准
```

所有功能共用同一套纪律，这也是"稳定优先"的具体含义：

1. **模板必须来自真车**。R79、自动转向灯、ALC 都要求先看到真实原厂帧，没见到就什么都不发，
   绝不用猜的载荷合成。
2. **同一恢复周期内要新鲜**。发送前检查 epoch 和源总线的新鲜标记；bus-off、重初始化、
   维护模式都会推进 epoch，让旧决策自动作废。
3. **改字段就重算校验**。特斯拉帧用加和校验（`teslaAdditiveChecksumPure`）加 4 bit 计数器，
   改完必须重算；算不出来就不发。
4. **失败就放弃**。入队失败只记计数器并在面板上显示，不会退化成"发个大概值"。

### 8. 上电、休眠与恢复

```mermaid
sequenceDiagram
  participant N as NVS
  participant C as CAN 任务
  participant W as Web / Wi-Fi
  participant O as OTA 守卫
  N->>N: nvs_flash_init，读车型
  alt 没有有效车型
    N-->>W: SAFE SETUP：只开 Web/OTA，不碰 CAN
  else 车型有效
    N-->>C: 载入全部配置（特征/NAG/ULC/R79/0x331 缓存）
    C->>C: XL2515 SPI 复位 → TWAI 500k 启动
    C->>C: 起 canA(5) → canB(4) → canSup(3)
    C-->>W: 再起 web(1)，然后拉起热点
    W->>O: 跑满 30s 且 CAN+Web 都活，才确认新镜像
  end
```

| 场景 | 判据 | 动作 |
|---|---|---|
| 任务卡死 | 心跳超过 3s 没更新 | 硬重启 CAN 子系统 |
| 车辆休眠 | 两路同时静默 ≥ 5s | 转入被动等待，不误判为故障 |
| 唤醒 | 静默后又有帧 | 重新开一次 0x331 补发窗口 |
| 单路失联 | 一路 4s 无帧、另一路正常 | 重新初始化，冷却 10s 防抖 |
| bus-off | TWAI 报 `BUS_OFF` / XL2515 报 TXBO | 主动恢复，计数写 NVS |

`tlssc_replay.h` 的补发窗口和上面这套恢复逻辑联动：上电开 60 秒、10 Hz；检测到休眠唤醒后
先来 5 秒 20 Hz 的高频段；车自己开始发 `0x331`（2 秒内有新帧）就立刻让位，回到原厂跟随。
补发用的载荷只从真实帧缓存，第一次使用没有缓存就什么都不发。

### 9. 网络与升级

```mermaid
stateDiagram-v2
  [*] --> APUp: 热点 T2CAN-XXXX 先起来
  APUp --> Joining: 6s 后开始尝试上行
  Joining --> APUp: 15s 超时 / 1.5s 硬失败
  Joining --> UplinkUp: 关联成功
  UplinkUp --> APUp: 上行断开
  UplinkUp --> Parked: 20s 没有手机连着热点
  Parked --> APUp: 20s 窗口到期
  Parked --> Parked: 恢复失败，5s 后重试
```

- **单射频**是硬约束：AP 和 STA 抢同一个信道，所以策略是"AP 先起并固定信道，上行按同一信道
  直连"，扫描用 40 ms 微切片，不会把正在看面板的手机踢下线。
- **热点名字永远是 `T2CAN-XXXX`**：收起只是暂时关闭，20 秒后会再开一次窗口，手机仍能找到。
- **OTA 两道门**：新镜像必须活过 30 秒、并且 CAN 与 Web 都初始化完成才确认；否则 bootloader
  自动回滚到上一版。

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
esptool.py --chip esp32s3 -p <COM> write_flash 0x0 T2CAN-ws2ch-v3.30.3-ws2ch.10-zh.factory.bin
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

固件内的“检查更新”只认 GitHub 的**正式版**。作者自己上车验证过的版本才会
升为正式版；未验证的一律先发 **pre-release**，不会自动推送到你的设备。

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

## 免责声明与使用边界

本项目是面向 **CAN 总线协议研究、嵌入式开发学习与台架验证** 的开源技术项目。代码、固件、
文档与在线安装器均按「现状」（AS IS）提供，不附带任何明示或默示担保，包括但不限于适销性、
特定用途适用性与不侵权担保。

**一、使用范围**

1. 仅限封闭场地、实验台架、离线环境，或个人对**自有车辆**进行的学习性研究。
2. **不得在公共道路、高速公路或任何可能危及人身与财产安全的场景使用**；不得用于营运车辆、
   租赁车辆、试驾车、共享车辆或任何第三方车辆。
3. 本项目定位为协议研究与互操作性验证工具，**不是破解工具**。不提供、也不鼓励任何规避厂商
   安全机制、付费功能授权、地区限制或监管要求的能力，不提供代客刷写、付费解锁或实车改装服务。
4. 辅助驾驶与车辆控制属于安全关键系统。任何非原厂报文注入都可能使系统进入厂商未验证的状态。
   由此产生的事故、人身伤害、财产损失、保修失效、年检或保险争议，由使用者自行承担。

**二、合规责任**

使用者应自行确认其行为符合所在国家或地区的法律法规、无线电与电磁兼容要求，以及车辆制造商
的服务条款与保修条款。机动车改装、排放、灯光与辅助驾驶功能的相关法规差异很大，本项目不做
合规性判断，也不构成法律意见。

**三、责任限制**

在适用法律允许的最大范围内，作者与贡献者不对因使用或无法使用本项目而产生的任何直接、间接、
附带、特殊或后果性损害承担责任，包括但不限于数据丢失、设备损坏、车辆损坏、人身伤害及第三方
索赔。刷写前请自行备份分区与 NVS，并确认具备回滚手段。

**四、商标与隶属关系**

Tesla、Model 3、Model Y、Model S、Model X、Autopilot、FSD 等名称与标识均为其各自权利人的
商标。本项目与 Tesla, Inc. 无任何隶属、授权、赞助或背书关系，亦未获得其技术支持。

**五、权利通知**

若权利人认为本仓库内容侵犯其合法权益，请通过 issue 与我们联系，我们会核实后及时处理。
