# ROC OS 0.0.4 合并测试镜像与 RG35XX SP 首测

2026-12-27 UTC · [离线校验清单](../build-support/validation/feedback-combo-20261227.json) · [此前的单项验证](FEEDBACK_VERIFY_20261226.md) · [GitHub 反馈](GITHUB_FEEDBACK_REVIEW_20261226.md)

本页记录已上机的 **`ROC_OS_ARM64_ver0.0.4-feedback-test1-combo1.img.gz`**。后续修改和复测步骤见 [combo2](FEEDBACK_COMBO2_20261228.md)。两版均为 Android 10 `user` 增量测试镜像，面向干净测试卡。正式下载仍见[发布页](PUBLIC_DOWNLOADS.md)。机型适配和功能验收分开记录。不要保留旧 userdata 混刷新版 WebView。

| 对象 | 字节 | SHA-256 |
| --- | ---: | --- |
| gzip | 830,136,263 | `1db4c8a5ca678d6f72565aa54a0b74d2e5d5290a88fa764a8b81b59999c0fcfe` |
| 解压后 IMG | 32,434,554,368 | `91c7adf8c23d986110ec27ad0c64640719d84514d285c1e2e14d1d17ac8bf66f` |

## RG35XX SP 首次上机

本次已完成的设备端观察、MTP 往返、蓝牙扫描及视频记录见 [RG35XX SP 实机回归](RG35XXSP_REGRESSION_20261227.md)。下列步骤保留作 combo1 复测参考。

1. 先确认写卡程序已完整读回并释放卡。掌机关机，收好原卡，测试卡放 TF1，TF2 留空。先断开充电线、HDMI 等外设，开盖冷启动。
2. 默认显示 35XX 组。看清菜单后，在机型行左右选择 **35XX SP**，核对 640×480、翻盖、无摇杆。若最初显示 `35XX H` 且光标在机型行，向右一次应显示 `35XX SP`。`RGSP` 和 `34XX SP` 是另外两种机型。保持“保存为启动默认”未勾选，移到“启动系统”，按一次 A。仅在焦点仍在机型行时对应 ↓、↓、A。若画面损坏或焦点不明，停止操作，记下最早的异常画面。
3. 首次初始化和扩容可能耗时数分钟，期间保持供电，不强制重启。到桌面后检查方向键、A/B、返回桌面、屏幕四角和按键焦点。用数据线连接电脑与掌机的数据口，按需在掌机上确认这台电脑的 USB 调试请求。若没有提示，可以直接按下表从界面验收。
4. 先记录初始状态，再测试开关和配对。重启如再次进入菜单，重新确认 **35XX SP**。测试结束正常关机后才换卡。原卡可独立回退，不需要清除设备数据。

| 顺序 | 可观察的通过条件 | 若出现问题，先记录 |
| --- | --- | --- |
| 1. 蓝牙启动 | 设置里显示蓝牙，能稳定开启，进入“配对新设备”后能看到已置于配对模式的外设 | 开关是否回弹、是否只有扫描页异常，Wi-Fi 当时是否开启 |
| 2. 蓝牙手柄 | 与自有手柄完成配对，有实际按键输入，掌机按键仍可用 | 能发现、能配对、能输入分别记录。有条件再测 BLE 游戏手柄 |
| 3. 蓝牙音频 | 耳机实际发声，音量和暂停有效，断开后扬声器恢复 | 界面显示连接与真实音频输出分别记录 |
| 4. 恢复与共存 | 开关三次，Wi-Fi 联网时扫描和播放，合盖休眠再开盖，正常重启后重连 | 第一次失败发生在哪个动作，是否影响 Wi-Fi、屏幕或本机输入 |
| 5. 通用回归 | MTP 传输、首次选桌面、系统键盘与可选俄语、WebView 网页、AVC/HEVC/VP9 播放 | 对照[单项步骤](FEEDBACK_TEST_20261226.md)，播放成功还要核对解码器 |
| 6. 外设与关机 | HDMI 热插拔及声音切回，正常关机后接充电线看电量画面 | 分开记录有画面、音频输出与充电画面，不改充电阈值 |

## 蓝牙范围

下表是启动菜单的精确机型 ID。厂商页面用于判断产品配置。板级连线、不同批次芯片和 Android 运行结果仍应逐机确认。[RG35XX SP 官方说明](https://anbernic.com/products/rg35xxsp)列出蓝牙 4.2，原厂适用范围限蓝牙手柄，因此把手柄放在耳机之前验收。

| 机型与厂商资料 | `ro.boot.roc_model` | 本包行为 |
| --- | --- | --- |
| [RG35XX Plus](https://anbernic.com/en-gb/products/rg35xx-plus)、[H](https://anbernic.com/products/rg35xx-h)、[SP](https://anbernic.com/products/rg35xxsp)、[Pro](https://anbernic.com/products/rg35xxpro) | `rg35xxplus`、`rg35xxh`、`rg35xxsp`、`rg35xxpro` | 启用 |
| [RG40XX H](https://anbernic.com/products/rg40xx-h)、[V](https://anbernic.com/products/rg-40xxv) | `rg40xxh`、`rg40xxv` | 启用 |
| [RG34XX](https://anbernic.com/products/rg34xx)、[SP](https://anbernic.com/products/rg34xxsp) | `rg34xx`、`rg34xxsp` | 启用 |
| [RG CubeXX](https://anbernic.com/products/rg-cubexx)、[RG SP](https://anbernic.com/products/rg-sp) | `rgcubexx`、`rgsp` | 启用。RG SP 的独立板级连线尤其需要复核 |
| [RG28XX](https://anbernic.com/products/rg28xx)、[项目中的 35XX 2025／35XX+](ROC_OS_H700_TWELVE_MODEL_TEST8_20261116.md) | `rg28xx`、`rg35xx_2025` | 按现有无无线模块配置关闭。2025 借用 Plus 显示参数，不继承其蓝牙能力 |
| 缺失或未知 ID | 其他 | 不发布蓝牙 SKU，不启动蓝牙 HAL |

十款启用机型复用 RTL8821CS 方案。社区在工程版验证了 H5 握手、固件下发、扫描和重启保持，[见 patch3](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch3)。交叉核对了 [Linux 的 Plus 设备树](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/allwinner/sun50i-h700-anbernic-rg35xx-plus.dts)和 [KNULLI 的 SP 设备树](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg35xx-sp/boot_package/rg35xx-sp.dts)。设备树可能复用，单独出现 UART 节点不能证明焊有蓝牙模块。

补充核对了 [BaseOS 的 11 份目标清单](https://github.com/pvaibhav/BaseOS/tree/9544334f7e5ca0c27016a638b190a36cf1051df8/build/manifest/prepared)。其 10 个带蓝牙的 ID 与这里逐一相符，[RG35XX SP](https://github.com/pvaibhav/BaseOS/blob/9544334f7e5ca0c27016a638b190a36cf1051df8/build/manifest/prepared/rg35xxsp.json)和 [RG SP](https://github.com/pvaibhav/BaseOS/blob/9544334f7e5ca0c27016a638b190a36cf1051df8/build/manifest/prepared/rgsp.json)均显式启用，RG28XX 关闭。该项目没有单列本项目的 35XX 2025。[BaseOS 启动脚本](https://github.com/pvaibhav/BaseOS/blob/9544334f7e5ca0c27016a638b190a36cf1051df8/rootfs/overlay/mnt/vendor/ctrl/setBluetooth.sh)同样使用 RTL8821CS、ttyS1、115200 和 H5。这里由 Android 蓝牙 HAL 管理串口，不能再同时运行 Linux 的 hciattach。

## 包内改动与核验

- 通用包保留 USB/MTP、混合 Wi-Fi 网络、首次设置、默认桌面、按键和摇杆、合盖识别、横竖屏与选机修复。RG28XX 与其他机型共用启动代码，位置在默认组按音量加或减各自走三组处。仅在界面清晰时操作。独立 `-rg28xx-menu` 包的临时首屏指向与本包不同。RG28XX 只完成逻辑与仿真验证。
- 六个单项合到同一套 system 和 vendor。包含三种视频解码路径、修正六处错误 ELF 位数、WebView 153.0.8010.37、HDMI 插拔与 48 kHz 双声道、关机充电显示、可选俄语键盘及多机型蓝牙。保留原输入法词库和软件解码列表。没有一并引入工程版 root、系统升级写盘或第三方系统服务。
- 蓝牙以选机 ID 在 early-init 设置 SKU，按 SKU 提供 feature 与 VINTF 声明。boot 时再核对机型和 SKU，才设置 UART1 的访问权限并启动服务。沿用现有固件及内核，对 H5 串口设置流控与 RTS，保留 DTR，查找唯一 `sunxi-bt` 设备，检查断电、上电、状态回读及异常清理。媒体和蓝牙的两条 ueventd 权限规则合并核对。[合并脚本](../tools/release/feedback_combo.py) · [厂商库](../tools/release/feedback_radio_vendor.py) · [机型与权限检查](../tools/release/check_feedback_radio.py) · [内核检查](../tools/release/check_feedback_radio_kernel.py)
- 从压缩包重新解出，确认 GPT、启动区、干净的 userdata 与备份 GPT 均符合预期。核查 system 3,667 个条目和 vendor 526 个条目。交叉比对[八个旧包](../build-support/validation/feedback-20261226.json)对应内容，除版本属性外 47 个目标文件中，43 个哈希相同，4 个按合包预期改变，涉及两份蓝牙 init 文件、`libbt-vendor.so` 及 `ueventd.rc`。通用和合并两层累计移除 17 个失效预编译相关文件。
- 蓝牙离线测试覆盖 51 份 BSP 输入的指纹、6 组 UART 模拟、10 轮电源与开关循环、12 个套接字启动失败点、11 个配置反例、15 + 13 项 SELinux 访问检查。实际内核代码在模拟外设上执行了 7 组电源和 4 组串口控制测试。固件分段信息只描述包内文件，无法证明实机下载成功。A2DP、AVRCP Target、GATT、HID Host 均检查到所需组件，真机配对和音频仍需单独测试。
- 屏幕与输入复核包括 20 个旋转相关场景、307,200 像素和 45 个摇杆场景。重跑 157 个选机用例。取出合包中的 ARM64 选机程序模拟首屏，确认 `35XX H` → 右 → 下 → 下 → A 的输出是 `rg35xxsp` 且 `save_default=false`。两条菜单路径和回退均已检查。详细数字及明细哈希见本页开头的清单。
- 另在普通稀疏文件里模拟 63,864,569,856 字节的 TF1。提取本包启动 ramdisk 的 ARM64 工具，经 QEMU 执行 GPT 调整、文件系统检查、扩容和复查。前六个分区条目不变，两份 GPT 校验通过，userdata 文件系统从 20 GiB 扩至约 49.27 GiB，再检查无须重复扩容。实机设置里可用容量还会扣除文件系统开销和已用空间。模拟未覆盖实机分区表重读、断电或卡槽时序。

## 只读观察

先在本机核对 USB 设备的序列号、产品、型号及当前 transport，排除旧设备和其他掌机。已确认的设备可用 `adb -t <transport> shell -T sh -s` 从标准输入传入 [feedback_radio_readout.sh](../tools/release/feedback_radio_readout.sh) 的 LF 原文。不要使用未选目标的 `adb shell`。脚本不向设备保存文件，不改开关，不导出原始 dumpsys、硬件地址、设备名或配对列表。

RG35XX SP 预期 `model=rg35xxsp`、`clamshell=1`、`boot_complete=1`、`sku=1`、`bluetooth=1` 和 `bluetooth_le=1`。打开蓝牙后看 `hal=running`、`adapter=ON` 及各服务。`?` 或 `unobserved` 表示没有读到确定值。普通 shell 特别可能看不到 rfkill 状态。服务存在也不能替代手柄输入和耳机出声验证。若发现机型、版本或翻盖标记不对，先核对所插系统卡和启动选择。

## 原工作站复查

沿用[原始输入要求](FEEDBACK_VERIFY_20261226.md)。已保留的通用候选、平台签名组件、蓝牙协议栈和应用、BSP、WebView 与其他本地依赖均需通过哈希核对。只用低压力入口串行执行。以下值对应本次产物。重建得到不同压缩哈希时，先查清差异再将复核参数指向实际生成的包。

```powershell
$general = '8a94669b45af34d7bd2b0944604802b1422afe2a2493474c6e883877cd1f6aa0'
$combo = '1db4c8a5ca678d6f72565aa54a0b74d2e5d5290a88fa764a8b81b59999c0fcfe'
.\tools\build_h700_low_pressure.ps1 -Targets H700FeedbackTests -Execute
.\tools\build_h700_low_pressure.ps1 -Targets H700FeedbackRadio -Execute
.\tools\build_h700_low_pressure.ps1 -Targets H700FeedbackCombo -FeedbackSha256 $general -Execute
.\tools\build_h700_low_pressure.ps1 -Targets H700FeedbackComboVerify -FeedbackSha256 $combo -Execute
```

各步分别写入新的本地输出目录，保留之前的候选和失败现场。第一步包含[只读脚本的离线用例](../tools/release/test_feedback_radio_readout.py)。最后一步从头检查压缩镜像及其内容。以上命令不会写卡。
