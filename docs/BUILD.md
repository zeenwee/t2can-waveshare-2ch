# T2CAN · Waveshare ESP32-S3-CAN-2CH 构建与发布说明

## 固定依赖

| 项目 | 值 |
|---|---|
| Arduino CLI | 1.6.0 |
| 核心 | `esp32:esp32@3.3.12` |
| 库 | `autowp-mcp2515@1.3.1` |
| FQBN | `esp32:esp32:esp32s3:FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,CDCOnBoot=cdc,PSRAM=opi,LoopCore=1,EventsCore=1` |
| 额外宏 | `-DBOARD_WAVESHARE_S3_CAN_2CH` |

`PSRAM=opi` 必须显式给出。这块板是 ESP32-S3R8（8 MB 八线 PSRAM），菜单默认的 quad 会让
固件起不来。

## 一次生成全部产物

```powershell
python tools/release.py `
  --arduino-cli <arduino-cli.exe> `
  --esptool <esptool.exe> `
  --boot-app0 <esp32核心目录>/tools/partitions/boot_app0.bin `
  --out dist
```

脚本做的事：

1. 按语言重新生成 `index_html.h`（源文件 `dashboard_source.html` / `zh-CN/dashboard_source_zh-CN.html` 保持不动）；
2. 两个变体各编译一次；
3. 校验：镜像大小、`esptool image-info` 段、必须存在的函数符号与功能字符串；
4. 生成整片镜像（`esptool merge-bin`，`0x0` 起）；
5. 写 `dist/manifest.json`（字节数与 SHA-256）。

任何一项校验失败都会非零退出，不会产出“看起来成功”的包。

### 校验为什么要看字符串

单调用点的 `static` 函数会被内联，`.text` 里没有符号。所以 `REQUIRED_SYMBOLS` 只列出
多处调用的函数；单点函数改用“只有它才会写出的字符串”证明（例如
`<BODY>Success</BODY>`、`webLoopMaxGapMs`、`331replay`）。

## 只编一个语言（调试用）

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

产物在 `Final-Build/`，命名 `*.ws2ch.OTA.bin` / `*.ws2ch.FULLFLASH.merged.bin`。

## 发布清单

1. `dist/` 四个 bin + `manifest.json` 上传到 GitHub Release（tag `v3.30.3-ws2ch.10`）；
2. `gh-pages` 分支放 `web/` 的内容（**必须是仓库根目录**，manifest 里的路径是相对的 `bin/...`）；
3. GitHub Pages 指向 `gh-pages` 根。

### 发版通道：默认预发布

```powershell
python tools/make_release.py dist            # 预发布，未实车验证的版本都用这个
python tools/make_release.py dist --stable   # 正式版，只有实车验证过才用
```

不加 `--stable` 时脚本会写成 GitHub 的 **pre-release**，并在说明开头自动加上
“未实车验证”的提示。这一点是硬要求：

- 固件内的在线更新检查走 `/releases/latest`，该接口**只返回正式版**，
  所以预发布不会被自动推给别的用户；
- 预发布可以随便提 tag、随便重发，不会占掉“最新正式版”的位置给外人造成误升级。

只有你自己上车跑过一趟、确认 CAN 和功能都正常，才加 `--stable` 升正式版。

## 发布前的硬性检查

- [ ] 两个变体都过了 `release.py` 的全部校验；
- [ ] `web/bin/factory-*.bin` 与 `dist/*.factory.bin` 的 SHA-256 一致；
- [ ] `manifest-*.json` 里的 `offset` 是 `0`（整片镜像）；
- [ ] `README.zh-CN.md` 里的接线表与 `docs/WIRING_X179.md` 一致；
- [ ] 明确写出“未在真车验证”，并且没有用 `--stable` 发版。

## 不要做的事

- 不要为了“更实时”去调 CAN 任务优先级或循环节拍；上游的时序是唯一被验证过的部分。
- 不要在 `loop()` 主干里加阻塞调用；`loop()` 只做 1 秒节拍。
- 不要把 `WiFi.mode()` 从 `WIFI_AP_STA` 改成 `WIFI_STA`：热点是唯一的救砖通道。
