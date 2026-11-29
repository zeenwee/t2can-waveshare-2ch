# 变更记录

## v3.30.3-ws2ch.2

只改 0x331 免重启的唤醒路径，其余（CAN 时序、任务优先级、TWAI/XL2515 参数）不动。
参考对象是 ESP32-P4 三路 CAN 项目
`VictorHall6055/P4can-universal-noreboot-plus`（v3.35.3.3 起）对同一个问题的修法。

### 唤醒重开窗口：从「等 0x331」改成「看总线」

旧实现只在 `0x331` 本身消失 >15 s 后重现时才重开窗口。两个真实场景会被漏掉：
车机重启但 `0x331` 一直是热的；整车唤醒后车机已在读 DAS、而 `0x331` 还没开始发。

- 新增 `tlsNrDetectWake()`：`TX epoch` 变化、`canRecoveryWakeCount` 变化、
  任意 CAN B 帧静默 >6 s 后恢复，三者任一都重开窗口。
- 静默锁存只在「静默结束」时消费一次，避免唤醒后每帧都重开窗。
- `0x331` 自身的静默判据从 **15 s 收紧到 6 s**。

### 唤醒后 5 秒 20 Hz 抢占补发

车机重读 DAS 就在唤醒后最初几秒，原来的固定 10 Hz 有可能整段错过。
现在窗口开头 5 s 用 50 ms 周期（20 Hz），之后回落到 100 ms（10 Hz），
单窗口 600 帧上限不变，总注入量不增加。

### 诊断

`/api/tlssc-replay/status` 新增 `wakeRearmCount`、`busIdleLatched`、
`wakeFastPeriodMs`、`wakeFastWindowMs`、`wakeGapMs`、`periodMs`。

### 没有借鉴的部分

- **NAPT 中继上网**（P4 的 `p4_uplink.h`）：我们的 STA 是「模块加入同一网络」，
  不是「模块替客户端转发」，手机本来就有外网，不需要 NAPT。
- **伪公网地址 `100.100.1.1`**：Android 客户端才需要绕过 `192.168.x.x` 限制。
- **CAN GPIO 动态改脚**：这块板引脚固定，多一个可改错的入口没有收益。
- **最高优先级抢占任务**：上游把 0x331 补发放进独立高优先级任务。我们的补发在
  CAN B 任务内同步执行，再加一个更高优先级任务会改变已经被验证过的调度。

## v3.30.3-ws2ch.1

首次发布。基线为上游 `06066060606060/t2can-universal-unlock` v3.30.3（`7463e08`），
目标硬件固定为 Waveshare ESP32-S3-CAN-2CH / -2CH-U。

### 硬件

- 新增 `BOARD_WAVESHARE_S3_CAN_2CH`：TWAI `TX=15 / RX=16`，XL2515 `CS=17 / SCLK=21 /
  MOSI=41 / MISO=42`，`MCP2515_RST = -1`（无复位脚，全部走 SPI `Can_A.reset()`）。
- 删除 T-2CAN 目标，仓库只有一个构建目标与一条发布路径。

### 免重启（0x331 补发）

- 并入 `baicyber/t2can-no-reboot` 的 `tlssc_replay.h`：上电 60 s 窗口、10 Hz 主动补发，
  车端自己发 `0x331` 就让位，休眠唤醒重新开窗。
- 修：NVS 落盘原来只在仪表板轮询时发生，没开网页就丢缓存 → 改为 web 任务每秒检查。
- 修：`bannedCar` 在网页上没有任何开关，补发门控永远不满足 → 补 UI 开关与实时状态。

### 网络

- 新增外部 Wi-Fi（STA）：`wifista` NVS 命名空间，20/40/80 s 退避，OTA 期间暂停，
  AP 始终保持（`WIFI_AP_STA`），密码填错也能回到 `192.168.4.1`。
- 新增 mDNS `t2can.local`，链路变化时重新绑定。
- 新增 `captive_portal.h`：连模块热点自动弹出面板；已打开过面板的客户端，Apple 探测
  返回 `Success` 避免 iOS 丢掉 Wi-Fi。
- 修：STA 连上外网后 DNS 仍在劫持（`captivePortalStop()` 从未被调用），手机会被
  解析到模块、等于没有外网 → 现在按上行状态自动启停门户，并在重开时避免把未打开面板
  的客户端永久判成「可用」。

### 稳定性

- 新增 `ota_rollback.h`：接管弱符号 `verifyRollbackLater()`，新镜像保持
  `PENDING_VERIFY`，需同时满足 30 s 运行与「CAN 已初始化 + web 已启动」才确认；
  主动重启前先确认，避免把好镜像回滚。
- 新增 web 任务 loop-health：`webLoopLastGapMs` / `webLoopMaxGapMs` /
  `webLoopSlowCount`，只测量不改优先级与时序。
- 确认 OTA 维护路径在无复位脚时用 SPI 复位把 XL2515 留在 Configuration 模式，
  刷写期间不会继续收/发。

### 发布工程

- `tools/release.py`：中英文各出 OTA 与整片镜像，做尺寸、`esptool image-info`
  段校验、功能符号与字符串校验，并写 `manifest.json`。
- ESB Web Tools 安装器（`web/`），只支持 ESP32-S3 + 16 MB。

### 未验证

- 没有任何一项在真车上验证过。CAN 时序、任务优先级、TWAI/XL2515 参数沿用上游，
  未做改动。
