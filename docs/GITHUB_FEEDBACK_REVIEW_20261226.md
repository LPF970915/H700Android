# ROC OS 的 GitHub 反馈与下一版建议

> 2026-12-28 更新（北京时间）。[合包 combo1](FEEDBACK_COMBO_20261227.md)已在 [RG35XX SP 上检查](RG35XXSP_REGRESSION_20261227.md)。首启桌面、USB 默认值、大卡扩容和线纹排查见 [combo2](FEEDBACK_COMBO2_20261228.md)。再次核对[主仓库](https://github.com/LPF970915/H700Android/issues)和[社区分支](https://github.com/leisurehuang/H700Android/issues)时，未发现 12 月 25 日 UTC 之后更新的 Issue 或 PR。下文保留 12 月 26 日的单项范围与结论。

2026-12-26 盘点 · [主仓库](https://github.com/LPF970915/H700Android) · [正式版 v0.0.4](https://github.com/LPF970915/H700Android/releases/tag/v0.0.4) · [主线 389f2bc](https://github.com/LPF970915/H700Android/commit/389f2bc0743ee1c98501c78654bd997a355ba593) · [技术核对与验收表](GITHUB_FEEDBACK_EVIDENCE_20261226.md)

**建议把下一次官方发布定位为稳定性更新。** 先解决 RG28XX 用户看不清首启菜单、进系统后画面折行的问题，同时把下载入口、各机型验证范围和构建产物说清楚。主线已有的 Wi-Fi 和首启改动可以一起验收。后面的硬解、蓝牙、HDMI 各自出测试包，按实测结果逐项进入正式版。

本文保留[反馈盘点时的主线状态](https://github.com/LPF970915/H700Android/tree/389f2bc0743ee1c98501c78654bd997a355ba593)。后续改动见[分机型测试说明](FEEDBACK_TEST_20261226.md)和[离线验证记录](FEEDBACK_VERIFY_20261226.md)。

## 先做哪几件事

| 顺序 | 工作 | 交付判据 |
| --- | --- | --- |
| 立即处理用户反馈 | 给 [#9](https://github.com/LPF970915/H700Android/issues/9) 标记 RG28XX 已知显示故障，给 [#14](https://github.com/LPF970915/H700Android/issues/14) 指向维护者的海外镜像入口，给 [#13](https://github.com/LPF970915/H700Android/issues/13) 说明内核来源和缺口 | 中英文下载页、发行页、首启表说法一致。下载者能区分官方包和社区包，RG28XX 用户能在写卡前看到风险 |
| 第一项代码工作 | 修正选机模拟器的旋转测试，再验证 28XX 独立试屏入口和真实帧缓冲参数 | 显式错误角度必须被测试抓住。28XX 用户能看清菜单、一次启动、保存、冷启动、重新选机，Android 画面完整，原五组无回归 |
| 下一版候选 | 独立构建、锁定完整启动链和 Android 分区，验收 Wi-Fi、桌面、导航、MTP 与摇杆 | 用同一份候选包哈希复现通过。标清已测机型和未知项。28XX 未通过时明确标为已知故障，其他机型按实测范围发布 |
| 下一轮功能 | 优先验证硬解、WebView 更新和蓝牙，再按设备条件验证 HDMI、充电、OTG | 在官方 `user` 配置下按功能和机型留证，可独立回退。升级写盘功能另行评审 |

## 反馈有多集中

[主仓库全部 Issue](https://github.com/LPF970915/H700Android/issues?q=is%3Aissue)共 **13 条 Issue，10 条开放、3 条关闭**，另有 **1 条关闭且未合并的 PR**。共 54 条评论，最近一条是 12 月 21 日对 #14 的回复。13 条 Issue 来自 8 位提交者，其中 6 条来自同一人。#9、#12、#13 还没有评论。另查了 [leisurehuang 分支的 4 条 Issue](https://github.com/leisurehuang/H700Android/issues?q=is%3Aissue)、2 条 PR、6 条评论和 [patch1 至 patch8 的发布记录](https://github.com/leisurehuang/H700Android/releases)，单独归类。

- **反复出现最多的是下载。** #2、#11、#14 三位提交者都想从百度网盘以外获取镜像。#11 拿到社区包后关闭，#14 仍在询问官方包。
- **对正常使用影响最大的是 #9。** 目前只有一位提交者，但给了匹配正式包的哈希、跨版本复现和不同启动路径的结果。这个问题影响整台机器的可用性。
- **开放数不能直接当作故障数。** #3、#7 是系统能力请求，#5、#13 是开发资料请求，#6、#12 带来了外部项目。已关闭的 #1 仍包含官方版缺少的蓝牙和视频硬解能力。以下优先级按用户影响、证据和变更风险给出。

## 先分清用户手里的系统

| 版本或构建路径 | 可以确认的内容 | 仍待验证 |
| --- | --- | --- |
| [官方 0.0.4，11 月 22 日](ROC_OS_0.0.4_20261122.md) | Android 10 ARM64，五个试屏入口、十二个机型配置。已有按键和扳机修复、离线拼音、MTP 与授权 ADB 配置。以 Test20 为母包，仅改两处版本数字 | 维护者确认手头设备上的 Test20 可用。[发行记录](../build-support/releases/0.0.4.json)未给出十二台逐一复测记录。#9 与当前首启表有冲突 |
| [main，11 月 30 日](PUBLIC_BUILD_STATUS.md) | 增加 RTL8821CS 混合网络优先 WPA2、首启 AT4K 与导航初始化、联网探测默认值。旧偏好应保留 | 这些变化晚于官方镜像。主机测试已过，完整 Android 编译、正式配置实机验收待做。纯 WPA3、社区报告的热重启 SDIO 异常或 Wi-Fi 开关回弹不能据此报修复 |
| [公共自编入口](PUBLIC_BUILD.md) | 从指定 0.0.1 提取启动资产，重编 Android 用户空间，使用构建者自己的签名并新建空 userdata | 尚缺干净环境重建正式五组启动链、面板补丁、摇杆模块等的统一入口。自编包不能自动继承官方 0.0.4 的机型结论 |
| [社区 patch8](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch8) | 基于社区分支的工程验证版，包含蓝牙、硬解、WebView、HDMI、充电等多轮改动，主要实测机型是 RG35XX Plus | `eng`、可用 root ADB、自签密钥与官方条件不同。只移植有明确依赖和验收办法的改动，逐项在 `user`、SELinux Enforcing 上复测 |

10 月的 v5i 冻结资料用于追溯早期工程。该 IMG 早于随后的 USB 和网络修复。当前发行判断以 [0.0.4 版本记录](../build-support/releases/0.0.4.json)及其后的提交为准。

## 主仓库逐项处理建议

下表保留 GitHub 当时的状态。建议的拆单、回复、关闭条件都尚未在 GitHub 执行。

| 条目 | 反馈及现有证据 | 建议处理或关闭条件 |
| --- | --- | --- |
| [#1 蓝牙](https://github.com/LPF970915/H700Android/issues/1) · 已关闭 | RG35XX Plus 在 0.0.3 有无线驱动和固件，但无完整蓝牙栈。另有 [Cedar 视频问题](https://github.com/LPF970915/H700Android/issues/1#issuecomment-7057852030)。报告者提供了社区补丁 | 官方分别跟踪蓝牙和硬解。蓝牙按有硬件的机型验证配对、手柄、耳机、重连、休眠与 Wi-Fi 共存 |
| [#2 下载及安装](https://github.com/LPF970915/H700Android/issues/2) · 开放 | 19 条评论混合了海外下载、来源、写卡容量、俄语和 [ADB 可用但 MTP 不传文件](https://github.com/LPF970915/H700Android/issues/2#issuecomment-7080642222) | 下载并到 #14，来源并到 #5/#13，容量写进指南。MTP 单列复现，俄语单列界面核验，分别确认后再结案 |
| [#3 Root](https://github.com/LPF970915/H700Android/issues/3) · 开放 | 维护者已答复当前关闭 | 明确正式版继续默认关闭。收集需要权限的具体任务，有开发调试需求再评估独立工程版 |
| [#4 启动链](https://github.com/LPF970915/H700Android/issues/4) · 已关闭 | [维护者说明](https://github.com/LPF970915/H700Android/issues/4#issuecomment-7124156772)涵盖 TF1、BootROM、Boot0、U-Boot、内核、DTB、ramdisk、选机及切换根目录 | 整理为开机 FAQ，写清当前官方流程没有独立 Android Recovery 分区和受支持的 fastboot 刷机入口 |
| [#5 DTREE](https://github.com/LPF970915/H700Android/issues/5) · 开放 | 追问 RG35XX H 的设备树。[已有回复](https://github.com/LPF970915/H700Android/issues/5#issuecomment-7155142515)给出了模型表和 KNULLI 参考 | 分别标明 Android 产品目录、参考 DTS、镜像内两份 DTB 和最终交给 Linux 的树。补 RG35XX H 选机后的属性对照与导出说明 |
| [#6 Recovery](https://github.com/LPF970915/H700Android/issues/6) · 开放 | RG35XX H 的 [第三方 Recovery](https://github.com/gtr85566-coder/rocosrg35xxhrecovery)，讨论备份、恢复、升级与 sideload | 普通 ADB 安装 APK、Recovery sideload 和整卡恢复分开说明。只在独立实验分支验证升级包签名、目标、断电与回退 |
| [#7 GApps](https://github.com/LPF970915/H700Android/issues/7) · 开放 | 延伸到签名伪装及 Root | 先问需要运行的应用及具体报错，按 WebView、架构、Play 服务依赖分类。正式版暂不默认引入这些高权限改动 |
| [PR #8 社区合入](https://github.com/LPF970915/H700Android/pull/8) · 关闭未合并 | 提交者报告蓝牙、Wi-Fi、Recovery、B 键和 AT4K 等改动。官方[版本差异](https://github.com/LPF970915/H700Android/compare/v0.0.4...389f2bc0743ee1c98501c78654bd997a355ba593)只有一部分对应逻辑 | 以实际主线差异为准。后续按子系统逐项审查，保留贡献来源，避免重复移植已有修复 |
| [#9 RG28XX](https://github.com/LPF970915/H700Android/issues/9) · 开放 | 0.0.4 哈希匹配，用户报告首屏不可读，选机后 Android 重复、镜像、折行，强制 28XX 菜单也异常，0.0.3 同现 | **P0，阻塞 28XX 可用性声明。** 先把首屏可达、已选机菜单、Android 显示拆开，按[附录](GITHUB_FEEDBACK_EVIDENCE_20261226.md)逐段定位。不要让用户继续盲选或改写启动环境 |
| [#10 USB OTG](https://github.com/LPF970915/H700Android/issues/10) · 开放 | U 盘与 2.4 GHz 鼠标接收器都需要掌机充当主机。维护者已答复暂不支持 | 标为功能请求。先明确各板型接口、供电、角色检测和安全退回条件。有验证能力时先试 HID，后验存储与挂载隔离 |
| [#11 海外镜像](https://github.com/LPF970915/H700Android/issues/11) · 已关闭 | 用户通过社区 patch5 获得可用下载，并回传照片 | 保留已有讨论，补官方入口及两种包的辨别方法。不能用这张照片认证官方 0.0.4 |
| [#12 ANDR36OID](https://github.com/LPF970915/H700Android/issues/12) · 开放 | [RG35XX H 上的 Android 11 / LineageOS 18.1 移植](https://github.com/gtr85566-coder/rg35xxh-andr36oid-port) | 作为外部参考，比较输入、休眠、图形及兼容性。记录单机型范围后可转资料索引。先稳住现有 Android 10 线 |
| [#13 内核源码](https://github.com/LPF970915/H700Android/issues/13) · 开放 | 需要重编 **0.0.1** 的内核以调优。仓库能核对配置、ABI 和部分补丁，公共入口提取内核二进制 | 发布版本来源表，明确精确源树、厂商补丁、工具链、构建参数和 `Module.symvers` 能提供哪些。精确重编仍待验证 |
| [#14 Google Drive](https://github.com/LPF970915/H700Android/issues/14) · 开放 | 要求下载官方 0.0.4。现有评论只指向社区发布页 | 可立即给出 #2 维护者分享和压缩包哈希。等异地实际下载校验后再把该入口标为已验证镜像 |

## 不用改固件就能减少的问题

1. **把真正的下载入口放在同一处。** [官方发行页](https://github.com/LPF970915/H700Android/releases/tag/v0.0.4)的附件提供指南和校验，系统镜像走外部分享。[官方百度入口](PUBLIC_DOWNLOADS.md)之外，维护者已在 [#2 的评论](https://github.com/LPF970915/H700Android/issues/2#issuecomment-7077766106)给出 [Google Drive 文件夹](https://drive.google.com/drive/folders/1PxBGe1aMSHR3tAqZTHB19Ir66WlqDlVj?usp=drive_link)。本次匿名访问能看到相同文件名和大小，未重新下载云端文件验哈希，跨地区下载仍待确认。
2. **把容量写在下载按钮旁。** 官方压缩包 `ROC_OS_ARM64_ver0.0.4.img.gz` 为 735,536,681 字节，解压为 **32,434,554,368 字节**。#2 中那张标称 32 GB 的卡可用字节数小于整卡镜像。按[维护者建议](https://github.com/LPF970915/H700Android/issues/2#issuecomment-7080426887)用 64 GB 或更大的 TF1，校验时注明压缩包与整卡哈希的区别。
3. **修订机型说明。** [首启表](H700_BOOT_GUIDE_0.0.4_zh-CN.md)目前把 28XX 列为“0 次”。应加上首屏和 Android 显示已知问题，注明 35XX 2025 借用 Plus 配置的验证边界。把“有机型配置”“实机进入系统”“按该版本完成验收”分列。
4. **同步仓库说明。** 仓库简介仍停在 DisplayAuto Test2；[中文首页](../README.md)和[英文首页](../README.en.md)还写着 1,766 个目标、633 个仓库输入。主线实测已为 1,769 和 636。建议首页链接[当前构建状态](PUBLIC_BUILD_STATUS.md)，历史发行记录保持原值。
5. **把反馈模板改短。** 收集机型和硬件版本、官方或社区及文件哈希、新卡或已保存、最早出错画面、复现次数、预期与实际。连接问题加主机系统和外设种类。只需脱敏的局部照片、字段或计数，避免收集整份日志、设备标识、账号和网络信息。

## 社区改动怎么取舍

以下实机结果来自对应的社区作者。对官方包的核对只覆盖附录列出的静态文件和主机行为。

| 功能与来源 | 值得借鉴的证据 | 官方版下一步 |
| --- | --- | --- |
| Wi-Fi / 首启 · [patch2](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch2)、[patch3](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch3) | 混合加密、探测结果、开关回弹、首次进入 AT4K 是不同故障。主线已采纳部分思路 | 先测 2.4/5 GHz、纯 WPA2、混合与纯 SAE，区分枚举、关联、地址、上网探测。保留已有桌面和探测配置。官方 supplicant 域已有降权能力，遇到回弹先取具体错误，保持 Enforcing |
| 蓝牙 · [patch1](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch1)、[patch3](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch3) | Plus 有 UART1/H5、流控、rfkill、电源、固件、权限、HAL 和系统应用的接通经验，报告能扫描、开关状态保留 | 从 Plus 单机开始，补齐 VINTF、服务及最小权限。验证 HID 和 A2DP，重启自动重连、休眠唤醒、Wi-Fi 共存，再按板型扩展。无对应硬件的机型避免反复拉起服务 |
| 视频硬解 · [patch4](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch4) | 社区报告 H.264、HEVC、VP9 各解到 Surface 121 帧。官方镜像也有三份 32 位库位于 64 位目录，媒体注册配置偏向软解 | **优先做独立候选。** 核对插件清单、ABI、组件注册及 Cedar 设备权限。既按组件名强制测试，也按 MIME 观察默认选择。长播、拖动、休眠和损坏输入都需有结果，保留软解。编码另测 |
| WebView 和输入 · [patch5](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch5) | 社区集成 Cromite 153、可选 LeanKeyboard。官方包内 WebView 版本为 74.0.3729.186 | 单独评估 Android 10 的提供方配置、签名、双 ABI、后续更新、内存和回退。保留离线拼音及手柄操作，实测俄语离线切换与重启保留 |
| HDMI 音频 · [社区 #2](https://github.com/leisurehuang/H700Android/issues/2#issuecomment-7431178207)、[patch6](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch6) | 社区修复了热插拔事件到 AudioService 的传递和声卡名称匹配，报告接电视出声、拔出回扬声器 | 官方配置可见 `sndhdmi`。先核对目标机实际 ALSA 卡名、extcon 事件、音频策略和当前输出，再改路由。开机已插、播放中插拔、耳机抢占都要测 |
| 摇杆 · [社区 #4](https://github.com/leisurehuang/H700Android/issues/4#issuecomment-7540999709)、[PR #5](https://github.com/leisurehuang/H700Android/pull/5)、[patch7](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch7) | 社区自编 vendor 混入旧模块，启动校验拒绝加载。官方 0.0.4 的模块与两处校验值已吻合。社区在无杆 Plus 上的加载测试未覆盖 40XX 真杆 | 移植打包一致性检查。RG40XX H 双杆、V 单杆、35XX H 双杆分别验证方向、回中、两杆独立和游戏映射，无杆机不产生假输入 |
| 关机充电与翻盖 · [社区 #1](https://github.com/leisurehuang/H700Android/issues/1#issuecomment-7569645991)、[PR #3](https://github.com/leisurehuang/H700Android/pull/3)、[#6](https://github.com/leisurehuang/H700Android/issues/6#issuecomment-7569732514)、[patch8](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch8) | Plus 上确认充电动画及无盖误启修复。官方已有按所选机型和翻盖标志判断的路径 | 验证实际启动的充电服务、帧缓冲权限、电量节点与多种面板。保留 RG34XX SP、RGSP、RG35XX SP 三款的合盖与唤醒，另测无盖机不启动服务 |
| Recovery v2 · [patch6](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch6) | 社区报告可升级 system/vendor。旧版评审记录与 v2 的行为要分开验证 | 安装前用设备信任的公钥验签，校验版本与分区范围。错误包应零写入、无整卡恢复回退。验证跨版本数据、签名兼容、断电恢复后再评估开放 |

## 排期建议与发布门槛

**第一轮，稳定性。** 可把候选暂称为 `0.0.5-rc1`，版本号仅为建议。优先修 28XX 的可观测性和可达性，同时整理公共打包流程。将已提交的联网、桌面、导航改动放入一份可追踪的 `user` 候选。先跑 [十二机型验收表](GITHUB_FEEDBACK_EVIDENCE_20261226.md)，未拿到实体的机型保留“待验证”。出现原有机型无法启动、错写默认机型、存储误挂载、输入失控或数据损坏时停止扩大测试。

**第二轮，应用与外设。** 分开试做视频硬解和 WebView 更新，蓝牙先限定 RG35XX Plus。HDMI 与关机充电先收集官方同版本复现。逐项记录改动前后的启动耗时、可用内存、掉帧、功耗条件和失败回退；缺少对照时不宣传性能提升。OTG 需等各板型的实际端口及供电证据。

**长期维护。** 官方镜像声明 Android 10 / SDK 29、安全补丁日期 `2019-12-05` 和 `dev-keys` 标签。日期无法列出实际回补内容，标签也无法证明使用了哪把密钥。建议先核实发布证书、可更新组件与补丁来源，明确能持续维护的范围。WebView 更新需要验证系统实际选中的提供方。大版本升级单独评估，使用同一组游戏和掌机操作场景与当前版本对照。[Chromium 提供方说明](https://chromium.googlesource.com/chromium/src/+/HEAD/android_webview/docs/webview-providers.md) · [AOSP 发布签名](https://source.android.com/docs/core/ota/sign_builds) · [SELinux 验证](https://source.android.com/docs/security/features/selinux/validate)

**发布时给出的最小证据**应包括镜像文件名和哈希、源码及外部输入版本、分区与模块一致性、测试机型和次数、已知失败、回退条件及新旧数据兼容结论。仅修改文档、跑过主机测试、社区关闭了 Issue，都不能替代候选包真机验收。

## 可直接用于跟进的回复草稿

以下是按原帖语言整理的草稿，尚未发送。

### #9　RG28XX

> 谢谢你提供完整哈希和不同启动路径的对照。你的 0.0.4 哈希与正式包一致。已确认现有五个试屏入口没有单独使用 28XX 的竖屏配置。选定 28XX 后，菜单和 Android 各有独立的旋转处理，还需要确认实际输出在哪一段开始折行。
>
> 如果手边已有照片，能否提供一张最早出错的画面？如果方便，也请提供同一静态界面的系统截图和屏幕照片，遮去账号、网络名等个人信息。这能帮助区分系统合成和面板输出问题。无需再盲选、修改启动环境或重刷。

### #13　Kernel source

> The [public build](https://github.com/LPF970915/H700Android/blob/389f2bc0743ee1c98501c78654bd997a355ba593/docs/PUBLIC_BUILD.md) extracts the prebuilt kernel from the pinned 0.0.1 image. I verified that the embedded configuration matches [this 4.9.170 config](https://github.com/LPF970915/H700Android/blob/389f2bc0743ee1c98501c78654bd997a355ba593/android/h700-android10/device/roc/rgsp/input/kernel/h700-4.9.170.config). The [Longan BSP](https://github.com/LPF970915/H700Android/blob/389f2bc0743ee1c98501c78654bd997a355ba593/docs/H616_ANDROID10_PROVENANCE_20260902.md) is a reference. I haven't verified an exact source revision, vendor patch set and toolchain that reproduce the 0.0.1 kernel.
>
> For performance testing, please keep the target version explicit. The kernel images in 0.0.1 and 0.0.4 share that configuration, but differ in the panel support code. The repository's [ABI checker](https://github.com/LPF970915/H700Android/blob/389f2bc0743ee1c98501c78654bd997a355ba593/tools/h700_kernel_abi.py) targets the 0.0.1 kernel.

### #14　Google Drive

> The maintainer shared a [Google Drive folder](https://drive.google.com/drive/folders/1PxBGe1aMSHR3tAqZTHB19Ir66WlqDlVj?usp=drive_link) in [#2](https://github.com/LPF970915/H700Android/issues/2#issuecomment-7077766106). It lists `ROC_OS_ARM64_ver0.0.4.img.gz` (735,536,681 bytes). Please check the downloaded archive against the [official release checksum](https://github.com/LPF970915/H700Android/releases/tag/v0.0.4) before use.
>
> SHA-256 of the compressed file is `4a4e9fd4e980b7d9effd3d23f4d423bedd8a615705de3175d6bb333b4df0e53e`. The image expands to 32,434,554,368 bytes, so a 64 GB or larger card is recommended. Please let us know whether the download works in your region and the checksum matches.
