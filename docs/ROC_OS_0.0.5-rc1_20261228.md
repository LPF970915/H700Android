# ROC OS 0.0.5 RC1 发行说明

2026 年 12 月 28 日 · H700 · Android 10 `user` · **本地候选版，尚未发布，实机结果待确认**

**`ROC_OS_ARM64_ver0.0.5-rc1.img.gz` 仅供维护者本地测试，未提供下载。** 本仓库提供源码和验证摘要。[公开下载页](PUBLIC_DOWNLOADS.md)仍对应 0.0.4。RC1 包含 [combo2](FEEDBACK_COMBO2_20261228.md) 的全部改动，在已校验的底包上重新合成，没有全量重编 Android。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| `ROC_OS_ARM64_ver0.0.5-rc1.img.gz` | 830,111,243 | `a47ebb837cc8da5aa0c04367110db9b90629682f1a0e830103a6e77da3b3b9bb` |
| `ROC_OS_ARM64_ver0.0.5-rc1.img` | 32,434,554,368 | `f8ad51125fb3798d647d67472f16cfcc0c59e3a9a06dc9bc72f34925ac388fe5` |

用本仓库的 `python tools/release/check_download.py <镜像路径> --full` 顺序核对压缩文件和原始 IMG 的摘要。工具只读本地文件，结果应为 `unpublished release candidate`。卡的实际容量至少要达到解压后的字节数，部分标称 32 GB 的卡容量不足。请保留原系统卡用于回退。

## 相对 0.0.4 的主要变化

- **默认桌面**　保留 H700 选机菜单。系统首次设置组件撤销自己的 HOME 入口后，在退出前指定内置 AT4K，避免首次设置时弹出桌面选择框。用户以后仍可手动更改默认桌面。
- **USB 文件传输**　首次设置时将尚未配置的解锁后 USB 模式设为 MTP。保留已选择的模式、锁屏保护和 ADB 独立授权。请使用支持数据传输的线缆和掌机的数据口，分别检查电脑能否识别设备和浏览文件。
- **大容量 TF1 卡**　重新读回分区表，等待内核确认目标容量后再检查和扩展数据区。处理 ext4 末组过小的边界，继续拒绝异常布局和文件系统。若开机没有 Logo 或看不到可读的选机菜单，自动扩容尚未运行，需另查早期引导、读卡和屏幕。
- **机型与画面**　12 个机型配置分为 6 组，RG28XX 独立试屏。加入竖屏方向及帧缓冲检查。RG28XX 花屏与玩家报告的撕裂线仍待实机确认。请勿照搬正式版的五组切换次数，画面不可读时请停止按键。
- **无线与外设**　按[机型表](FEEDBACK_COMBO_20261227.md)为 10 个有蓝牙硬件的配置启用蓝牙，排除 `rg28xx` 和 `rg35xx_2025`。保留 Wi-Fi、手柄、视频播放、WebView、HDMI、关机充电和俄文键盘等[前序改动](FEEDBACK_VERIFY_20261226.md)。

## 上机验收

[RG35XX SP 的现有实测记录](RG35XXSP_REGRESSION_20261227.md)来自 **combo1**。当时已完成 64 GB 卡开机、Windows MTP 文件往返、5 GHz 网络连接和蓝牙扫描，首次开机出现过桌面选择器。网页画面下部的短黑线曾间歇出现，后续检查未稳定复现。以下项目需在 RC1 上重新验收。

1. 优先用已知可启动的 64 GB 测试卡，写入前备份卡上数据。将压缩包解出 IMG，按整盘镜像写入 TF1 卡。首启核对菜单中的 `35XX SP` 和 640×480，避免误选 `RGSP` 或 `34XX SP`。从选机到 AT4K 全程观察有无桌面选择框，再按 HOME 检查。
2. 解锁后连接数据口，不手动切模式，确认能浏览并双向复制文件。分别观察拔插、锁屏再解锁、关闭调试后的表现。
3. 在真实 128 GB 或 256 GB 卡上记录首启耗时、最早异常画面、系统显示的数据区容量及第二次开机表现。首启扩容期间保持供电。正常关机后再开机，确认容量保持不变。
4. 用静态网格和移动条纹同屏外拍，对照截屏复查花屏与线纹。蓝牙分别验证扫描、手柄配对与输入、耳机音频、休眠后重连和 Wi-Fi 共存。

## 合包与复验

| 项目 | 核对结果 |
| --- | --- |
| `ro.roc.os.version` | `0.0.5-rc1` |
| `ro.build.display.id` | `ROC_OS_ARM64_ver0.0.5-rc1` |
| 相对 combo2 | 整卡仅 `system` 内 106 字节变化。将 `build.prop` 的两处版本字段及说明注释还原后，整个系统分区的 SHA-256 与 combo2 一致 |
| 其余区段 | 引导区、`vendor`、初始数据区和备用 GPT 摘要均相同，主、备 GPT 与分区长度已核对 |
| 离线读回 | 压缩包和原始 IMG 哈希均与合包时一致。核对系统目录 3,666 项、厂商目录 526 项、2 项签名和 3 项 DEX 检查 |
| 扩容回放 | GPT 覆盖 10 种容量、2 种恢复场景和 4 种异常拒绝场景。以镜像自带的空白数据区构造 3 个约 128 GB 的普通文件，每个模拟启动两次，只扩容一次，均通过只读文件系统检查 |

[校验摘要](../build-support/validation/roc-os-0.0.5-rc1-20261228.json)记录输入、产物、区段摘要及检查范围。版本修改采用等长替换，保留文件长度、inode 元数据和权限。系统分区经过只读 ext4 检查。保留平台签名，不内置预授权的 ADB 密钥。

本地复验使用[受限构建入口](FEEDBACK_BUILD_GUARD_20261228.md)。前两条分别以原始 combo2 和 RC1 压缩包的 SHA-256 选择输入。每条结束后检查退出状态和主机告警，再执行下一条。需要已保留的本地输入，公共覆盖层有独立的社区构建标识。

```powershell
./tools/build_h700_low_pressure.ps1 -Execute -Targets H700FeedbackRC1 -FeedbackSha256 92de718e1b7d22fea887c1392f1733b21ed76d9ac40d12d5a59d999f9b060b38
./tools/build_h700_low_pressure.ps1 -Execute -Targets H700FeedbackRC1Verify -FeedbackSha256 a47ebb837cc8da5aa0c04367110db9b90629682f1a0e830103a6e77da3b3b9bb
./tools/build_h700_low_pressure.ps1 -Execute -Targets H700FeedbackTests
```

合包结果见 `image-result.json`，独立解包结果见新任务顶层的 `verification.json`，源码回归结果见 `android-tests.json` 和 `prefix-result.json`。各目标只处理普通文件，不访问实体卡。
