# ROC OS 合并测试镜像 combo2

后续[0.0.5 RC1](ROC_OS_0.0.5-rc1_20261228.md)由本页的 combo2 重新合包。这里保留原包身份、校验值与回放记录。

2026-12-28（北京时间） · [RG35XX SP 上一轮实机记录](RG35XXSP_REGRESSION_20261227.md) · [上一版合包及蓝牙机型表](FEEDBACK_COMBO_20261227.md) · [构建主机限载](FEEDBACK_BUILD_GUARD_20261228.md)

**`ROC_OS_ARM64_ver0.0.4-feedback-test1-combo2.img.gz` 已合成并通过独立解包校验，尚未上机。** 本轮未写卡，未对外发布。它是基于已核对的 combo1 增量打包的 Android 10 `user` 测试镜像，沿用蓝牙、Wi-Fi、输入、六组面板、视频、WebView、HDMI、关机充电和俄语键盘改动。正式版仍为 [0.0.4](PUBLIC_DOWNLOADS.md)。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| 单个压缩镜像 | 830,111,272 | `92de718e1b7d22fea887c1392f1733b21ed76d9ac40d12d5a59d999f9b060b38` |
| 解压后 IMG | 32,434,554,368 | `ead715ba26b24516c6555a0bd690eb3222cc71a879bf9580d71f4d2692ba6879` |
| 独立验机工具 1.1 | 958,983 | `6b98e5764fb28e6c7be0ad4007911c17c943078b4c105d20c137c2ef2652a351` |

[校验记录](../build-support/validation/feedback-combo2-20261228.json)包含各区段摘要和 24 个输入文件的 SHA-256。合包后先完整读回，再在另一个空目录重新提取最终压缩包，结果一致。与 combo1 相比，仅 `prefix` 和 `system` 变化。启动归档只替换了扩容脚本。`vendor`、空白数据区和备用 GPT 与上一版逐字节相同。系统应用沿用平台签名，没有预先授权电脑的 ADB 密钥。

下一轮应使用干净的 TF1 测试卡，实际可用字节数至少要达到 IMG 大小。部分标称 32 GB 卡不足。不要混用旧数据分区。用 35XX SP 时先核对菜单中的 `35XX SP` 和 640×480，`RGSP`、`34XX SP` 是另外的机型。只需测试这一份系统镜像。独立验机工具仅用于复查，首次开机无需安装。

### 下一轮上机优先级

1. 先在已知能启动的卡上观察完整首启。从选机到 AT4K 期间不应出现桌面选择框。用 HOME 返回，再确认默认界面。保留原卡可回退。
2. 在未手动切换 USB 模式的条件下，解锁后连接数据口，检查电脑能否浏览文件、双向复制、拔插后自动恢复。纯 MTP 和启用调试分别检查。
3. 用真实 128 GB 或 256 GB 卡复查同一流程，记录最早异常画面、第一次到桌面的耗时和 `/data` 总量。正常关机再启动一次，确认没有循环扩容或重启。
4. 同屏外拍静态网格和移动条纹，复核下面的采样结果。蓝牙按[实机验收表](FEEDBACK_COMBO_20261227.md#rg35xx-sp-首次上机)继续检查手柄、音频和重连。

## 首启和 USB

| 场景 | 变更 | 下次上机要观察什么 |
| --- | --- | --- |
| 第一次进入 Android | [系统首次设置](../build-support/public/overlay/packages/apps/Provision/src/com/android/provision/DefaultActivity.java)在注销自己的 HOME 入口后、结束界面前，用当时可选的桌面指定系统内置 AT4K，并立即查询结果 | 从选机到 AT4K 全程不出现桌面选择框。按 HOME 应回到 AT4K。保留选机菜单，RG35XX SP 对应 `rg35xxsp` |
| 后续启动 | 保留原来的首选项和 HOME 角色初始化。仅处理 ROC 产品的首次系统用户，保留其他桌面的恢复入口 | 反复回桌面仍默认直接打开 AT4K。后续手动选择其他启动器时尊重用户选择 |
| USB 连接电脑 | 初次配置时，[ROC 初始化服务](../android/h700-android10/device/roc/roc_os_release_candidate/Provisioning/src/com/roc/os/provisioning/ProvisionReceiver.java)把尚未配置的解锁后 USB 功能设为 MTP，等系统回读后再记录完成。服务未就绪时留到下次启动重试 | 解锁后连接数据口，电脑应直接出现可浏览的便携设备。拔插后仍可双向传输。锁屏再解锁、调试关闭时的纯 MTP 分开记录 |

combo1 的系统目录里已经有 `at4k-home.xml`。在实际首启中，PackageManager 撤销过 HOME 首选项，随后出现选择框。只检查开机结束后的默认桌面会漏掉这一段。可对照 [Android 10 的首选项匹配与 setHomeActivity](https://raw.githubusercontent.com/aosp-mirror/platform_frameworks_base/android-10.0.0_r47/services/core/java/com/android/server/pm/PackageManagerService.java) 和[首次设置回归用例](../tools/release/test_feedback_first_home.py)。

USB 的当前功能与解锁后的默认功能分开保存。接上电脑时即使 `sys.usb.state` 显示 `mtp,adb`，也要另查 [UsbDeviceManager 的解锁设置](https://raw.githubusercontent.com/aosp-mirror/platform_frameworks_base/android-10.0.0_r47/services/usb/java/com/android/server/usb/UsbDeviceManager.java)。已有非空模式和完成首启后的用户修改继续有效。镜像不预授权调试密钥，不绕过安全锁。使用支持数据传输的线和掌机的数据口。电脑能看到 ADB 还不足以判定 MTP 通过。

## 大卡卡启动时先区分阶段

| 最早异常 | 对应路径 | 有用的记录 |
| --- | --- | --- |
| 没有 Logo、没有可读菜单 | 早期读卡、引导、面板匹配。此时尚未执行自动扩容 | 具体机型、TF1 实际字节数、写后完整读回是否相符、最早可见画面。先不要盲按或反复断电 |
| 有菜单，选机后长停在加载画面 | 启动脚本先定位 TF1、检查分区并选机，之后调整数据区，再挂载 Android。分区刷新、检查和扩容均可能在这一段耗时 | 区分一直停留、重启一次后继续、反复重启和跳到 Android 动画。若已有串口记录，保留最后一个 `ROC_` 阶段和错误类型 |
| Android 动画后停住，或容量仍小 | 继续核对 `/data` 是否读写挂载、可见总量及首次初始化 | 卡标称容量、系统显示的总容量、是否到过桌面。系统和文件系统保留空间会使总量小于卡容量 |

[扩容脚本](../tools/source64/storage/grow_userdata.sh)调整后会重新读回 GPT，等 p5、p6、p7 都出现且内核看到的 p7 扇区数与目标一致，再检查文件系统。最多等待 30 秒。若内核要求重读分区表后重启，继续使用原有的受控重启分支。错误的布局、UUID、文件系统大小和异常检查结果仍会被拒绝，不自动格式化。

另复现了一个具体边界。分区末尾有时只够容纳很小的 ext4 块组。随包的 resize2fs 可以成功返回，但会舍弃放不下元数据和保留空间的末组。旧流程在随后精确比较块数时返回 4。新流程按已识别的几何参数计算合法目标，只有恰好等于可用整组边界才接受这种差额。无备份超级块的典型边界为 563 与 564 个 4 KiB 块，带备份的组单独算。可对照 [e2fsprogs 1.44.4 的 adjust_fs_info](https://raw.githubusercontent.com/tytso/e2fsprogs/v1.44.4/resize/resize2fs.c) 和[存储回归用例](../tools/source64/storage/test_grow_userdata.py)。

该边界取决于卡的实际扇区数，没有发现统一的 64 GB 上限。普通文件回放无法覆盖真实卡槽、控制器、分区节点刷新、断电、扩容卡或坏块。无法把所有大卡反馈都归于这个问题。

### 最终包内工具的回放结果

从压缩包重新提取 20 GiB 的初始 `/data`，为每个容量制作独立的稀疏文件副本。使用包内 ARM64 BusyBox、GPT、e2fsck 和 resize2fs 程序。模拟内核刷新分区节点，真实执行分区表和文件系统处理，只操作普通文件。三种容量各运行两次启动脚本，第二次都没有重复扩容。最终只读 e2fsck 全部通过。详见[回放程序](../tools/source64/storage/replay_seed.py)。

| 模拟容量（字节） | 末组余量（4 KiB 块） | 最终文件系统（4 KiB 块） | 结果 |
| ---: | ---: | ---: | --- |
| 127,999,882,752 | 563 | 28,573,696 | 合法舍弃不足的末组，第二次识别该尾差 |
| 127,999,886,848 | 564 | 28,574,260 | 正好达到阈值，末组保留 |
| 128,000,000,000 | 591 | 28,574,287 | 正常扩至完整可用块数 |

另有 10 个 GPT 容量点覆盖本次 SP 测试卡、常见大卡、2 TiB 及临界扇区数，验证了 2 个可恢复和 4 个应拒绝的异常场景。小型 ext4 文件还复现了旧流程状态码 4，覆盖 4 个边界和 8 次启动。2 TiB 仅验证分区计算和回读，未在该容量做完整扩容。

## 花屏、线纹与视频

上一轮 SP 的静态测试图稳定，网页底部有过短暂黑线，软件截屏也捕捉到异常。四组视频呈现记录均有 121 帧。[同机补测](RG35XXSP_REGRESSION_20261227.md#再次连线补测)中移动条纹的 64 次窗口采样与 10 帧截屏没有发现错位，网页底部 96 次窗口采样与 36 帧截屏未复现黑线。尚无同一时刻的外部录像，无法确定玩家看到的线纹与本次采样同源。保留既有显示参数，未改面板时序、频率或电压。RG28XX 的菜单、旋转和帧缓冲仍待对应机型验证。通用包默认从 35XX 组起步，屏幕不可读时不要盲选。

| 复查内容 | 判断方法 |
| --- | --- |
| 静态网格、开机图 | 记录是否始终同一位置、边缘折回或全屏重复。若选择器阶段已出现，优先核对机型、实际面板和 framebuffer 宽度、行跨度 |
| 网页下方短黑线 | 独立的 `ROC_OfflineCheck_1.1.apk` 内进入「04 内嵌网页」。等约 10 秒，看窗口采样数、含黑点帧数与失败数。只采页面底部背景 |
| 滚动时错位 | 进入「06 移动竖条」。正常情况下每一行的条纹位置一致。32 次采样中分开记录错位、异常色和复制失败。可同步用外部相机拍屏，保留肉眼所见的出现位置与滚动方向 |
| 视频卡顿 | 「03 视频解码」播放完毕后保留该页，读取同一 SurfaceView 的呈现时间，核对回调数、呈现数和最大间隔。播放器回调数量单独记录 |

[窗口采样](../tools/release/feedback_probe/WindowSamples.java)在应用内使用 PixelCopy。[原始截屏分析器](../tools/release/feedback_screencap_rows.py)可对同一测试区域独立统计合成后图像。二者采样时点不同。若窗口内也能采到，先排查应用绘图和缓冲区。若仅合成截图有，继续隔离合成及读回。若外拍有而两种软件采样都正常，还需复核显示输出、同步、面板和相机滚动快门。一次阴性结果不能排除间歇问题。离线工具不申请权限，不随系统安装。

## 只读复查

只在已核对型号、序列号、系统版本和当前 transport 的授权连接上使用。将单个脚本的 LF 原文传入 `adb -t <transport> shell -T sh -s`。脚本不选设备、不清日志、不改设置。尽量在首次进入桌面后立即取样。

- [首启、USB 和数据区](../tools/release/feedback_boot_readout.sh)同时看 `home=at4k`、`log_factory_home=resolved` 和 `log_resolver_main`。只有见到相应日志才可解释计数。Android 10 的 [am_create_activity](https://raw.githubusercontent.com/aosp-mirror/platform_frameworks_base/android-10.0.0_r47/services/core/java/com/android/server/am/EventLogTags.logtags)缺少类别字段，MAIN 选择器还要结合画面判断。日志轮转后的 0 不能证明首启从未弹窗。
- USB 先看 `usb_unlocked_mtp=1`。解锁并连线后再看 `usb_configured=1`、`usb_applied=1`、`usb_state=mtp` 或 `mtp,adb`，最后在电脑上实测文件往返。`data_ext4=rw` 与 `data_total_kib` 是挂载结果，不代表整卡字节数。
- [蓝牙](../tools/release/feedback_radio_readout.sh)、[面板](../tools/release/feedback_display_readout.sh)、[视频呈现](../tools/release/feedback_frame_readout.sh)分别检查。蓝牙仍按 10 款启用、2 款关闭的机型表配置。发现设备、成功配对、手柄输入、音频和重连要分别验收。
- `?`、`unavailable` 或 `insufficient` 表示资料不足。只汇总数值和现象，不上传设备标识、原始日志、密钥或截屏。

## 合包和复核

三段任务均已在[短周期限额](FEEDBACK_BUILD_GUARD_20261228.md)下独立完成。每次服务启动都回读了单核 10% 的实际配额和源卷 ext4 错误数 0。没有并行运行三个任务。表中全机 CPU 为 Windows 约每 2 秒采样所得的峰值，包含其他程序。服务 CPU 时间是累计运行时间。主板电压不可读。

| 已完成的任务 | 服务时长 | 服务 CPU 时间 | 服务内存峰值 | 全机 CPU 采样峰值 |
| --- | ---: | ---: | ---: | ---: |
| 合包和第一次读回 | 65 分 46 秒 | 393.654 秒 | 5,122 MiB | 37.3% |
| 独立解包与大卡回放 | 40 分 41 秒 | 242.647 秒 | 5,122 MiB | 25.5% |
| 源码、选机与面板回归 | 77 分 35 秒 | 464.553 秒 | 1,759 MiB | 30.6% |

- 两份新系统应用与单独预编译的签名产物一致。首次设置对旧版及新版各测 14 个场景，复现了旧版首选项失效，检查了新版的设置顺序和异常回退。另有 35 次初始化模拟、9 次 USB 模式切换和 5 个应拒绝的 USB 配置。
- 从最终包读取 3,666 个系统条目和 526 个厂商条目，核对 20 组旋转场景、45 组摇杆检查、面板分派及 RG28XX 初始化事件。蓝牙配置覆盖 10 个有硬件的机型，排除 `rg28xx` 和 `rg35xx_2025`。仅有上一版 SP 的扫描记录，不能推断所有机型配对和音频均成功。
- 额外的源码回归基于上版选机与点屏代码，单独核对 6 组、12 款机型、157 组选机、228 组启动脚本、88 组早期显示、28 组帧缓冲和 24 组时序。回放基准的引导区 SHA-256 与 combo1 相同。combo2 更换了扩容脚本，完整引导区的哈希另列在 `images[0].ranges.prefix`。
- [只读校验工具](../tools/release/check_download.py)的固定清单可辨认 11 份镜像和两版验机工具。其中只有 `ROC_OS_ARM64_ver0.0.4.img.gz` 是正式镜像。其余条目均标记为未发布测试。校验工具不接受从待验文件旁边自行读取的参考哈希。

### 本地复验入口

下面是本次使用的项目目标，要求保留本地上游包、源码树、签名材料和上一版合包。独立解包一项可直接针对现成的 combo2 执行。逐条检查前一项退出状态和主机负载再继续。重新合成时使用新任务实际输出的 `COMBO2_SHA256`，文件系统时间等因素可能使新包哈希不同。

```powershell
./tools/build_h700_low_pressure.ps1 -Execute -Targets H700FeedbackCombo2 -FeedbackSha256 1db4c8a5ca678d6f72565aa54a0b74d2e5d5290a88fa764a8b81b59999c0fcfe
./tools/build_h700_low_pressure.ps1 -Execute -Targets H700FeedbackCombo2Verify -FeedbackSha256 92de718e1b7d22fea887c1392f1733b21ed76d9ac40d12d5a59d999f9b060b38
./tools/build_h700_low_pressure.ps1 -Execute -Targets H700FeedbackTests
```

上面三个目标只处理项目内的普通文件，不读取或写入实体卡。合包结果为 `image-result.json`，复验以独立工作目录顶层的 `verification.json` 为准。`readback/verification.json` 只包含前段检查。回归还需查看 `android-tests.json` 和 `prefix-result.json`。
