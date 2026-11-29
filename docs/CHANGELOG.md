# 变更记录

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
