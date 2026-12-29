# H700Android 全项目复核与 0.0.5 验收计划

2026-12-29 · [当前状态](CURRENT_STATUS.md) · [RC1 发行说明](ROC_OS_0.0.5-rc1_20261228.md) · [十二机型验收表（CSV）](H700_RC1_MATRIX_20261229.csv) · [输入盘点表（CSV）](H700_RC1_INPUT_AUDIT_20261229.csv)

> 后续进展见[第一阶段修复与恢复手册](H700_STAGE1_RECOVERY_20261229.md)。下文保留首次盘点时的故障、文件数量和建议，便于对照修复前后的变化。

**结论是保留现有 RC1，先上 RG35XX SP 做对照测试，同时修通公共构建。** 本地的单镜像已通过整包复核。当前仓库没有这份 RC1 的真机验收结果，也没有从干净公开环境重建同等功能的记录。此时重打包会改变测试基准。适合开始定向测试，暂不适合宣称全机型稳定。

## 一、决策和顺序

| 优先级 | 风险与影响 | 下一步 | 完成依据 |
| --- | --- | --- | --- |
| P0，保全版本 | 仅凭远端 main 无法还原当前 RC1 验证环境 | 对照 39 项输入和上游依赖，审查新增文件、换行和脱敏，建立可回取的源码检查点 | 从新检出的工作区复核文件哈希、底包、工具版本及合包路径。私钥和镜像另行保留 |
| P0，公开构建 | 工作区的新扩容脚本与 0.0.1 提取器共用旧哈希，实测会被拒绝 | 分离原始脚本和替换脚本的校验，先做小测试再做受限完整构建 | 真实底包提取通过，损坏任一输入都被拦下，新 ramdisk 回读正确 |
| P0，候选验收 | 首启桌面、USB 和扩容在 combo1 之后有变更 | 同一台 SP、同一份 RC1，先测已知 64 GB，再逐张换 128/256 GB | 无选桌面弹窗，解锁即能传文件，扩容后第二次启动正常且容量稳定 |
| P0，启动与显示 | 大卡停在加载和 RG28XX 菜单不可读都可能让系统完全不可用 | 暴露失败阶段，单独检查 28XX 首屏可达性。线纹另做同画面对照 | 能判断故障在选机前、扩容时还是 Android。28XX 实机能看清、能选对、无重复折行才标通过 |
| P1，硬件适配 | 蓝牙启用、功能声明和真机可用有差距 | 手柄、耳机、休眠重连、Wi-Fi 共存逐项测试，再查按键、翻盖、音视频和充电 | 每个宣称支持的型号有对应版本的证据。无无线模块及无盖机型也通过反向检查 |
| P1，维护与发布 | 多套配置、旧设备默认值、系统补丁与更新来源有缺口 | 统一机型校验，隔离旧测试工具，补组件和发布证据清单 | 误选设备、错误底包、陈旧收据均安全退出。公开文档可区分三类构建 |
| P2，拓展 | OTG、保数据升级、Android 11 涉及额外的板级或迁移风险 | 分开论证和试验，保留单镜像主线 | 有独立回退与验收记录后再考虑合入 |

P0 分别约束源码保全、公开构建和真机发布。提取器报错不影响测试已经校验的 RC1。缺少某款实机时可继续测试其他型号，该型号保留“待测”或“已知问题”。

## 二、当前到底交付了什么

| 对象 | 能确认的状态 | 证据边界 |
| --- | --- | --- |
| [GitHub 正式版 0.0.4](https://github.com/LPF970915/H700Android/releases/tag/v0.0.4) | 11 月 22 日发布，Test20 路线，五组菜单、十二个机型配置 | [正式版开机表](H700_BOOT_GUIDE_0.0.4_zh-CN.md)只对应该版。远端 main 与本地 HEAD 同为 [389f2bc](https://github.com/LPF970915/H700Android/tree/389f2bc0743ee1c98501c78654bd997a355ba593) |
| [公开构建](PUBLIC_BUILD.md) | H616 Android 10 基础源码、仓库覆盖层、指定 0.0.1 启动资产、构建者自己的签名。当前标识 `0.0.4-community` | 当前包含部分后续用户空间改动。六组菜单、各机型内核与驱动、交换空间及全部增量移植不能从这份清单直接推定 |
| [combo1](FEEDBACK_COMBO_20261227.md) | 单包集成六组面板、输入、无线、媒体、WebView、HDMI、关机充电和键盘等改动 | [RG35XX SP 记录](RG35XXSP_REGRESSION_20261227.md)只证明这台机器、这张卡和当次运行 |
| [combo2](FEEDBACK_COMBO2_20261228.md) → [RC1](ROC_OS_0.0.5-rc1_20261228.md) | 修首次桌面选择、解锁后 MTP 和扩容。RC1 复用 combo2，仅 system 内两处版本字段和相应注释共改变 106 字节 | 现有[校验摘要](../build-support/validation/roc-os-0.0.5-rc1-20261228.json)的全量重编、实机测试、发布批准均为 false。单项实验包无需叠刷 |

查源码时，从[产品目录](../android/h700-android10/device/roc/roc_os_release_candidate)和[公共覆盖层](../build-support/public/overlay)区分两条构建路径。[0.0.4 源码地图](TEST10_SOURCE_MAP.md)和[工具索引](../tools/README.md)可定位共用组件。RC1 的实际增量另看[合包入口](../tools/release/feedback_rc1.py)和[独立验证器](../tools/release/feedback_review.py)。

### 本轮直接验证

- 对 `ROC_OS_ARM64_ver0.0.5-rc1.img.gz` 流式重算压缩包、完整 IMG、启动前缀、system、vendor、初始 userdata 和备份 GPT 的 SHA-256，全部匹配。直接从镜像读取版本、引导脚本、权限声明和两组蓝牙机型条件。没有落地 32 GB 原始副本。
- 包大小 830,111,243 字节，SHA-256 为 `a47ebb837cc8da5aa0c04367110db9b90629682f1a0e830103a6e77da3b3b9bb`。原始 IMG 为 32,434,554,368 字节，SHA-256 为 `f8ad51125fb3798d647d67472f16cfcc0c59e3a9a06dc9bc72f34925ac388fe5`。按卡的实际字节数判定能否容纳，部分标称 32 GB 卡不足。
- 镜像为 Android 10、SDK 29、`user`、`0.0.5-rc1`，显示标识 `ROC_OS_ARM64_ver0.0.5-rc1`。上一轮独立解包记录还覆盖 system 3,666 项、vendor 526 项、2 项签名和 3 项 DEX。本轮没有重跑这些完整目录及签名检查。
- 只读检查了当前源码、原始归档的一部分、GitHub 公开记录和脱敏验收摘要。WSL 仅用于隔离的离线测试。本次没有编译 Android、重打镜像、刷卡、控制掌机、读取私人设备会话记录或对外发布。Git 文件数按添加本报告和表格前的工作区计算。

## 三、先解决构建复现问题

### 1. 确认会失败的公开构建步骤

[提取器第 14–26、69 行](../tools/public_build/extract.py)用 [boot-sources.json](../build-support/public/boot-sources.json) 的同一份哈希检查原始 ramdisk 和仓库路径。[打包器第 66–131 行](../tools/public_build/pack.py)又会把新脚本写回 ramdisk。只要新旧脚本不同，提取就会先失败。

本轮核对了指定 0.0.1 压缩包与 222,298,112 字节启动前缀的摘要，用真实 boot 内容在内存中直接调用 `verify_boot_sources`。原包四个脚本全部符合旧清单，仓库三个匹配，一个报 `SHA256 mismatch`。没有跑完整个提取流程。

| 对象 | 文件 | SHA-256 |
| --- | --- | --- |
| 参考归档和当前 HEAD | `grow/grow-userdata.sh` 对应的旧内容 | `24b0a5cb0cf2322eeaed34add37eecd7f349f93e6ff1bac3a7e17f654c55dd9f` |
| 工作区和 RC1 ramdisk | [grow_userdata.sh](../tools/source64/storage/grow_userdata.sh) | `f12208672bfe87ba141bcc4f4666e97719a4ad730f167840dcb17fdfd9a329d1` |

**建议的最小修复**是保留 0.0.1 参考哈希，另锁定替换路径和新版哈希。提取前先查仓库文件，提取时查归档原件，打包时核对替换件，重读最终成员、权限与唯一性。覆盖原件正确且替换件正确、任一篡改、缺失、重名、错误权限、CRLF 及陈旧收据。只覆盖旧哈希会让真实旧包失败，跳过校验会漏掉错误输入。

### 2. 本地源码和可重建性

| 证据 | 风险及处理 |
| --- | --- |
| 盘点时 Git 已跟踪 1,154 个文件，其中 38 个与 HEAD 不同，另有 95 个未跟踪。RC1 摘要 39 项全部与磁盘匹配，其中 6 项与 HEAD 相同、8 项改动、25 项未跟踪 | 33 项无法从当前远端 main 取得同一内容。先审查源码、工具、验证摘要及其依赖，再做版本检查点。不能把整个工作目录直接上传 |
| RC1 初次合包与独立验证两份输入有 38 项一致，差异已记为主机回放测试。更早 combo2 的 24 项只有 21 项仍匹配 | `build_feedback.py`、`feedback_review.py`、`replay_gpt.py` 现值均符合 RC1 摘要。分别保留版本记录，避免拿今天的工具覆盖历史证明。39 项也没有穷举全部上游源码、底包与构建中间件 |
| [guard_h700_host.ps1](../tools/guard_h700_host.ps1) 当前 177 个 LF，仓库 [Git 属性](../.gitattributes) 对 ps1 指定 CRLF | 模拟 CRLF 后 SHA-256 前缀从 `1c981c90` 变为 `feaddf18`。它会影响回执字节比对。对该文件固定现有字节并在新检出复核，勿全局改换行 |
| [公共清单](../build-support/public/source-manifest.json) 校验通过，1,774 个目标，641 个仓库输入、1,125 个基础源码输入、8 个参考镜像输入 | 仓库输入去重后 632 个，其中 10 个改动、7 个未跟踪。校验通过只覆盖本次检查的范围，启动脚本另有清单。未全读基础源包、重新提取 8 个外部文件或全量编译 |
| [v5i 冻结清单](baselines/h700-v5i-usb-network-20261028/source-lock.json) 364 项大小和哈希全部符合。公共清单直接引用其中 287 个不同路径 | 维护一张“发布版本 → 实际选用源码 → 输出文件”对照表。保留冻结字节。旧 v5i 镜像早于 USB 和网络修复，不能用于证明后续功能 |

建议最先增加一条不依赖授权设备、签名私钥和 WSL 的小型预检。对照 Git、换行、公开清单、启动来源、版本与收据，再在 Linux 上查权限、引导归档、镜像回读和完整受限构建。本地 `.github` 下可见问题模板，未见 Actions 工作流。自动化不应携带私有设备信息或打包密钥。

### 3. 合包工具本身也需要保全

[输入盘点表](H700_RC1_INPUT_AUDIT_20261229.csv)列出 **96 个不同路径**。它用来检查哪些源码和依赖容易遗漏。本表对前 39 项及最后 3 项使用了已有的校验值，其余 54 项只记录盘点时的磁盘值。核对 96 项的 Git 换行属性后，发现上文所述的 1 项不一致。不要根据此表删除未列出的文件。

| 分组 | 方法 | 本次结果 |
| --- | --- | --- |
| RC1 摘要 | 逐项读取 `source_sha256` 指定的文件 | 39 项全部匹配，含 16 个在下述导入链内的模块 |
| 额外导入候选 | 从 [feedback_rc1.py](../tools/release/feedback_rc1.py) 递归解析顶层绝对导入，连同入口找到 70 个本地 Python 文件，扣除与摘要重复的 16 项 | 新增 54 项，其中 29 项与 HEAD 相同、8 项改动、17 项未跟踪。包括 [pack.py](../tools/public_build/pack.py) 和 [feedback_additions.py](../tools/release/feedback_additions.py) |
| 本地引导验证 | 另查 [verify_final_handoff.py](../tools/boot_selector/twelve_model/verify_final_handoff.py) 第 18–30、157–166 行引用的 `audit.py`、`probe.py`、`real_fdt_probe.py` | 3 项均存在，SHA-256 与 `PINNED` 一致，且都被 `/out/` 忽略规则排除 |

最容易误删的是最后三项。[构建入口依赖](../tools/release/build_feedback.py)经 [Test20](../tools/release/package_h700_five_panel_test20.py) 和 [Test16](../tools/release/package_h700_shared_menu_test16.py) 加载上述引导验证模块。模块顶层会先导入 `probe`，校验却在 `main` 中进行。建议把经过审查的必要脚本放到有版本记录的测试目录，或提供带哈希的离线恢复方法。在加载前核对路径和文件内容，缺失或变化时直接报出具体文件。[独立验证器](../tools/release/feedback_review.py)还读取 `out/roc-os-0.0.4-20261122` 中的正式底包。**不能按目录名把整个 `out/` 当缓存。**

盘点按当前模块目录以及 `tools/release`、`tools`、`tools/public_build`、`tools/boot_selector/twelve_model`、`tools/boot_selector` 依次匹配本地 `.py`。静态结果不等于每条路径都会在运行时执行，也未穷举动态加载、外部程序、第三方库、上游镜像、签名、SDK 和 WSL 产物。下一步在隔离工作区记录合包和独立验证的实际输入，做一次缺文件的失败测试和一次从保全材料恢复的成功测试。

## 四、玩家能看到的问题

### 1. RG35XX SP 首测，用一张已知卡把变量分开

先核对测试包摘要、`35XX SP / rg35xxsp`、面板 8、640×480、翻盖、无摇杆。记录整段冷启动。可以正常看到机型选择菜单，要求消失的是 Android 桌面选择框。若已做过首次设置，仅能测后续启动，首启项继续留空待测。无需为补记录清数据。

| 顺序 | 要看的现象 | 通过条件与失败定位 |
| --- | --- | --- |
| 1. 首次桌面 | 从可读选机画面到 AT4K 全程，按 HOME，再查正常重启后的 HOME | 首次和后续都直接到 AT4K，没有出现桌面选择框。仅有 HOME 当前解析结果不够。保留用户主动改默认桌面的能力 |
| 2. 接电脑 | 已知数据线、数据口，记录连接时是否解锁。Windows 分开查 USB 枚举、便携设备、内部存储、读写 | 解锁后无需手选模式，用临时文件双向传输且 SHA-256 相同。再验开机前已接线、开机后拔插、锁屏时新接入、重新解锁、关闭调试后仅 MTP。不要求预授权 ADB，不以出现盘符为准 |
| 3. 屏幕和控制 | 静态网格、纯色、横向移动条纹、网页上下滚动、视频。实按全键和 L2/R2 | 网格边界完整，无重复、错位或短线。四向焦点、确认、返回、HOME、音量和扳机正常，无杆机无虚假轴 |
| 4. 蓝牙与休眠 | 扫描 → 自有手柄配对及按键 → 耳机实听及切回 → 合盖唤醒 → 共存 | 各项分开记录。观察合盖前后声音、背光、输入、网络及电量。能灭屏不足以证明深睡 |
| 5. 换卡对照 | 同机、同包、同供电条件，先 64 GB 再 128/256 GB，记录品牌、实际字节和首个异常画面 | 首启和二次启动均正常，数据容量合理且保持，测试文件仍可读。遇到异常先留证，不循环重启、不自动格式化 |

**首启过程要全程观察。** [combo1 实测](RG35XXSP_REGRESSION_20261227.md)中首次设置退出候选集合后约 34 ms 就绘制过桌面选择框，约 7 秒后进入 AT4K。那次 Windows 通过 WPD 往返了 68,000 字节，连接状态为 `mtp,adb`，解锁后默认 MTP 仍未设置。两个场景都能在最终看起来正常时漏掉问题。

RC1 的 [DefaultActivity](../build-support/public/overlay/packages/apps/Provision/src/com/android/provision/DefaultActivity.java) 在首次设置退出前指定系统 AT4K，[ProvisionReceiver](../android/h700-android10/device/roc/roc_os_release_candidate/Provisioning/src/com/roc/os/provisioning/ProvisionReceiver.java) 在开机后补做 HOME、输入法、网络、USB 等设置并独立记录成功。若 AT4K 不可用，仍保留回退入口。USB 仅在初始化且解锁功能为空时设置 MTP，回读条件是非空，不能证明当时选择的一定是 MTP。建议区分“本次已设 MTP”“保留用户自选模式”和“设置超时”，不强制覆盖。Android 10 也区分当前 USB 功能与解锁偏好。[AOSP UsbDeviceManager](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-10.0.0_r47/services/usb/java/com/android/server/usb/UsbDeviceManager.java#L827-L839)

### 2. 大卡“不开机”和“卡加载”分开定位

本轮实读 RC1 的 `/init`。它先找控制器和分区，再调用 `roc-selector-init.sh`，之后才运行 `grow-userdata.sh`。若选机脚本报错，仍可能进入诊断启动。因此单看黑屏无法确认代码走到了哪一步。**未找到固定 64 GB 上限的证据。**

| 最早可见现象 | 优先排查 | 建议增加的观测 |
| --- | --- | --- |
| 无 Logo、无可读菜单 | 镜像身份、实际卡容量、写入回读、读卡器、TF1 早期引导、选机前找不到 p5/p6/p7、初始点屏 | 同机小卡对照，记录背光、Logo 和首次可见画面。不凭黑屏断定是 ext4 |
| 菜单已花、重复折行 | 面板初始化、选机分组、旋转和行跨度 | 对照原生宽高、虚拟宽高、offset、stride、bpp 和方向。先停按键 |
| 选机后长时间“加载中” | GPT 检查和回读、内核分区刷新、ext4 检查和扩容、挂载、Android 接管 | 在已确认可用的屏幕上显示当前阶段、耗时、错误短码。串口保留对应原因，避免把处理中和已失败画成同一帧 |
| 桌面已到但容量不对，或第二次仍扩容 | p7 目标扇区、内核实际容量、文件系统块数、极小尾组、TF1 与 TF2 混淆 | 记录两次容量和是否执行 resize，先核对卡的可用空间及测试文件，再考虑修复 |

[GPT 程序](../tools/source64/storage/grow_gpt.c)使用 64 位容量计算，先备份、校验再写主表。[扩容脚本](../tools/source64/storage/grow_userdata.sh)核对内核所见 p7 大小、等待分区节点、处理极小尾组。内核未能重读时存在同步后重启路径。早期找卡和分区刷新各有约 30 秒等待，不能将其当作整个首启的时限。实际 `/init` 的失败处理输出到控制台或串口，随后循环等待，普通玩家看不出失败原因。建议保留拒绝异常布局和停止写入的行为，只增强提示。避免对正在修改文件系统的操作按固定时间强制中断。

现有 [GPT 回放](../tools/source64/storage/replay_gpt.py)覆盖 10 种容量、2 种恢复、4 种拒绝场景。[文件系统回放](../tools/source64/storage/replay_seed.py)是三个接近 128 GB 的普通文件，各模拟两次启动。它们无法模拟卡控制器、掉速、供电、真实内核事件或批次差异。SP 的 63,864,569,856 字节卡、约 48.79 GiB 数据区来自 combo1。

**扩容失败时，分区表可能已更新。** 本轮另用[现有临时文件夹具](../tools/source64/storage/test_grow_userdata.py)对 128 GB 目标做了 5 次失败模拟，未计入单元测试数量。只记录脚本调用次序，所有磁盘、扩容、同步、等待和重启操作均由模拟函数替代。

| 模拟条件 | 观察到的最后步骤 | 判断 |
| --- | --- | --- |
| 初始布局被拒，或布局已满足而数据区检查失败 | 分别停在 `--check` 和 `--check-volume` | 两者均未调用 `--apply` |
| 需扩大分区且数据区检查失败（`CHECK=4, VOLUME=1`） | `--check → --apply → --check → --check-volume` | 检查数据区时已经执行过更新分区表的步骤 |
| 需扩大分区且内核未刷新，或文件系统检查失败 | 分别在 30 次模拟等待和 `fsck` 后停止 | 也已调用 `--apply`。五次均未调用 `resize` 或重启 |

[C 助手](../tools/source64/storage/grow_gpt.c)会校验磁盘和分区身份，文件系统身份在单独的 `--check-volume` 中核对。因此错误退出可以保护后续扩容，但不能笼统承诺“失败全程无写入”。建议在正常扩容前先只读核对原数据区的身份和边界，将主表损坏时的恢复单列。至少要能区分“未改表”“已改表、待内核刷新”“文件系统检查失败”和“可挂载”，再用脱离设备的临时镜像验证各断点下次启动的行为。这项观察不能证明实际丢过数据，也未确认是玩家卡加载的原因。

### 3. RG28XX 和撕裂线纹分开取证

[正式版 #9](https://github.com/LPF970915/H700Android/issues/9)有版本和哈希依据，症状从选机就出现。RC1 [六组入口](../tools/boot_selector/twelve_model/portrait_menu.py)为 28XX 单列第 4 组，配置为原生 480×640、旋转 90°、目标 640×480。通用包仍从 35XX H 组开始。**需要先确认能否在默认组看清首屏并切到 28XX。** 不套用 0.0.4 的五组次数，不盲按 A 或保存。优先在同一套源码中验证可回退的一次性机型预选，保留一个主镜像。现有独立试屏包只作定位参考，不能当成 RC1。

SP 的 [combo1 对照](RG35XXSP_REGRESSION_20261227.md)中，网页底部曾采到局部黑点。后续移动条纹 2×32 帧、网页 3×32 帧的窗口 PixelCopy 和 46 帧系统截屏抽查未复现。当前未确认玩家的线纹与该现象同源。

| 同一内容、尽量同一时刻的结果 | 下一步 |
| --- | --- |
| 窗口 PixelCopy 也异常 | 固定应用、页面、视频解码路径，先查内容和渲染 |
| 窗口正常，系统截屏异常 | 核对图层、缓冲区、合成路径与帧序，排除采样时间不同 |
| 两种软件采样正常，仅肉眼或外拍有线 | 变换外拍快门、方向和运动速度排除相机条纹，再查 HWC、同步、送屏时序和面板批次 |
| 仅网页、仅视频、仅唤醒后或仅某机型出现 | 分开记录触发条件。固定其它变量，每次仅改一个参数对照 |

上述结果用来缩小排查范围，不能单凭一张图给面板或 GPU 定责。缺少对照时先保持现有屏参、频率和电压。

## 五、硬件能力和系统体验

### 1. 十二个配置、六个试屏组、十套面板程序

[选机组](../tools/boot_selector/twelve_model/portrait_menu.py)、[机型与面板](../tools/boot_selector/twelve_model/models.py)、[摇杆表](../tools/input_profiles/h700_profile_table.h)与[蓝牙设置](../tools/release/feedback_bt/roc-h700-bluetooth.rc)已按 ID 交叉核对。表中组号仅用于定位源码，括号为面板索引，均非按键次数。分辨率相同也可能需要不同初始化程序。

| 组 | 机型和面板索引 | 重点差异 |
| --- | --- | --- |
| 1 | 35XX H（1）、Plus（4）、35XX+ 2025（4）、Pro（9）、35XX SP（8） | 640×480。H/Pro 双杆，SP 无杆翻盖。2025 暂用 Plus 参数，关闭蓝牙，需核对板型 |
| 2 | 40XX V（7）、40XX H（6） | 640×480。V 单杆、H 双杆，查虚假轴、回中和两杆独立 |
| 3 | 34XX SP（0）、RGSP（0） | 720×480。都翻盖，前者双杆、后者无杆。与 35XX SP 分开记录 |
| 4 | 28XX（5） | 唯一原生竖屏 480×640，关闭蓝牙。先验可读性 |
| 5 | 直板 34XX（2） | 720×480。独立屏幕初始化，无盖不应启动合盖处理 |
| 6 | CubeXX（3） | 720×720、双杆。检查方屏缩放、候选栏、弹窗焦点和游戏映射 |

**蓝牙当前可以说“10 个配置已启用”。** 实读镜像的 SKU 与 HAL 服务两个名单相同，排除 `rg28xx`、`rg35xx_2025`。两者要验证不会错误声明蓝牙、启动 HAL 或反复重试。[社区方案和板级依据](FEEDBACK_COMBO_20261227.md)支持按精确 ID 选择 RTL8821CS、UART1、H5 路线，芯片、接线和固件仍需按批次确认。不要让两套程序同时占用串口。厂商对 [RG35XX SP](https://anbernic.com/products/rg35xxsp) 的蓝牙用途主要列手柄，故先验手柄，再单独验耳机。

combo1 的 SP 已看到 HAL、A2DP、GATT、HID Host 启动，扫描有 6 次发现通知，可能重复。没有 RC1 的配对、手柄输入、耳机出声和重连证据。[服务定义](../tools/release/feedback_bt/roc-h700-service.rc)使用 `disabled`、`oneshot` 和按机型启动。init 对这种服务退出后不会自动重启。[Android 10 init 文档](https://android.googlesource.com/platform/system/core/+/refs/heads/android10-release/init/README.md) 建议先测异常退出和用户开关后的实际恢复路径，确有缺口再做带次数和退避限制的恢复，继续遵守机型和 SKU 条件。

### 2. 单镜像需加强的公共逻辑

- **机型身份与电源。** 镜像读取到 `ro.product.device=rgsp`、`persist.vendor.rgsp.input_profile=rg34xxsp`、`ro.roc.user.candidate=rc5`、`ro.roc.source64.round=2`。[初始化条件](../android/h700-android10/device/roc/roc_os_release_candidate/Provisioning/src/com/roc/os/provisioning/ProvisionPolicy.java)和[释放启动唤醒锁的服务](../android/h700-android10/device/roc/roc_os_release_candidate/configs/roc-power-release.rc)仍使用其中的旧标识。蓝牙及[翻盖服务](../build-support/public/overlay/device/roc/roc_os_release_candidate/Lid/src/com/roc/rgsp/lid/LidService.java)已有选机条件。先在十二个 ID 上检查开机设置、`rgsp_android_bringup` 是否释放、合盖唤醒及待机掉电，再分离产品兼容标记与实际机型。直接改旧名字可能连带影响 MTP 和默认输入法。尚无证据认定其他机型一定无法休眠。
- **硬件声明。** RC1 vendor 内有 Wi-Fi、USB Host 及通用相机、定位、传感器、麦克风等声明，也有禁用触屏声明。静态 XML 只是输入。逐机比对运行时 `pm list features`、服务和真实外设，先排查没有无线模块的机型上是否有空开关、错误能力和反复重试。用同一份机型表交叉检查选机、蓝牙、翻盖、摇杆和诊断白名单。
- **OTG。** 连电脑时掌机作为 USB 设备，接外设时则需做主机，涉及 VBUS 供电、角色切换与枚举。[Android USB Host](https://developer.android.com/develop/connectivity/usb/host) 现有 MTP 验证不足以关闭 [#10](https://github.com/LPF970915/H700Android/issues/10)。先取得对应板型、端口和供电证据，再验 HID 和只读存储，核对拔出后能恢复 MTP。不要全局强切角色或让外接盘干扰 TF1。
- **测试工具。** [旧导航审计器](../tools/settings_nav_probe/audit.py)仍有固定设备、网络和串口默认值。应改为显式指定并复核序列号、机型、传输与版本，不匹配立即退出。禁止自动连接旧目标、重试方向键或把设备信息放进公开问题。新脚本也需在主机端先确认唯一授权目标。

### 3. 其他子系统的完成度

| 子系统 | 现有依据 | 建议补齐 |
| --- | --- | --- |
| Wi-Fi 与联网检测 | combo1 的 SP 在 5 GHz 完成关联和网络验证。混合网络按同时提供 PSK/SAE 时使用 WPA2 处理 | 2.4/5 GHz、混合网络、老保存项、热点登录、断线恢复和蓝牙共存。纯 WPA3 单列，不声称已打通。区分能关联、能上网、系统探测通过 |
| 手柄、系统导航和键盘 | 已有菜单、手柄检测、扳机映射、焦点保护、拼音和俄语键盘。俄文有 334 项 Java 检查记录 | 实体按键长按和连发、单杆和双杆、游戏内映射、唤醒后焦点、返回键、锁屏、权限弹窗、密码框及中英俄切换和重启保留 |
| 视频、网页与内存 | combo1 中 AVC、HEVC、VP9 的 640×360 短片九组均到 EOS。WebView 153 可运行离线页。SP 当时约 1 GiB RAM、2 GiB 交换空间，首启有 2 条低内存事件 | 对比冷启动、连续播放、拖动跳转、音画同步、浏览器与游戏切换。记录帧耗时、进程重启、内存、交换读写、温升和耗电。先量化再裁剪服务或调交换策略 |
| HDMI、音频与充电 | [单项验证](FEEDBACK_VERIFY_20261226.md)有 HDMI 路由事件模拟、关机充电画面与资源检查 | 开机已插、播放中插拔、蓝牙和耳机抢占、回扬声器要听到声音。关机充电要观察电量显示、拔线和再开机。画面可显示不代表充电控制已验证 |
| 游戏与应用兼容 | SP 的 combo1 报告 64 位系统及 32 位兼容。已能使用系统导航和虚拟鼠标 | 用可公开复现的离线样例分别跑 32 位和 64 位原生库，覆盖横竖屏切换、全屏退出、焦点恢复、存档和重启读档。双 ABI 声明无法代表每款游戏都能用 |
| 存储和兼容性 | 现有路线以全新 TF1 数据区为主。WebView 153 与旧 74 签名不同 | 补 TF2 有卡、无卡、只读和拔插对照，区分 MTP 可见范围与游戏存档权限。旧数据、签名冲突、WebView 更新和回退未验前，不承诺保数据升级 |

以上继承的实机结果均限于[原有 SP 记录](RG35XXSP_REGRESSION_20261227.md)。[离线移植与测试明细](FEEDBACK_VERIFY_20261226.md)可用于复查各自输入。

## 六、GitHub 反馈如何收尾

12 月 29 日复核[主仓库 Issue](https://github.com/LPF970915/H700Android/issues?q=is%3Aissue)，共 13 条、54 条评论，10 条开放、3 条关闭。[PR #8](https://github.com/LPF970915/H700Android/pull/8) 已关闭未合并，另计。#9、#12、#13 当时均无评论。以下是建议处理方式，本轮没有对外回复或更改状态。

| 开放反馈 | 可直接推进的工作 | 什么时候能给出结论 |
| --- | --- | --- |
| [#9 RG28XX](https://github.com/LPF970915/H700Android/issues/9) | 优先回应已知故障，收集分阶段照片和屏幕批次，提示无法看清时停按 | 能在同一台故障机上从冷启动到 Android 复现并对照验证，有可读的重选入口 |
| [#2 下载和安装](https://github.com/LPF970915/H700Android/issues/2)、[#14 海外下载](https://github.com/LPF970915/H700Android/issues/14) | 把官方渠道、社区包、有效字节数和两种哈希放在一起。将 #2 的 MTP 空目录、俄文界面与键盘分开处理 | 外部实际下载回算一致，MTP 有来回传输记录，俄文键盘与整机翻译分别给出覆盖范围 |
| [#5 设备树](https://github.com/LPF970915/H700Android/issues/5)、[#13 内核](https://github.com/LPF970915/H700Android/issues/13) | 给出[内核和设备树说明](KERNEL_AND_DEVICE_TREE.md)，分清产品目录、参考 DTS、两份静态 DTB、选机后实际交接值 | 已能解释已知来源。要支持重编 0.0.1，另需精确源树、厂商差异、编译器、命令、模块符号和输出对照 |
| [#10 OTG](https://github.com/LPF970915/H700Android/issues/10)、[#6 Recovery](https://github.com/LPF970915/H700Android/issues/6) | 各自做板级和升级实验，明示端口、支持板型、数据风险和恢复方式 | 真实外设能切换和退出。升级验证签名、适配目标、分区边界、断电及回退，拒绝错误包时无写入 |
| [#3 Root](https://github.com/LPF970915/H700Android/issues/3)、[#7 Google 服务](https://github.com/LPF970915/H700Android/issues/7) | 先记录应用、架构和报错，区分 WebView、Play 服务及权限依赖 | 明确支持边界，保留默认 `user` 安全配置。限制性或高权限改动单独评估 |
| [#12 Android 11 移植](https://github.com/LPF970915/H700Android/issues/12) | 对照 RG35XX H 上的输入、休眠、显示、音频和内存开销 | 先完成单板差异表与回退测试，再估算迁移到其余机型的成本 |

已关闭的 [#1 蓝牙与硬解](https://github.com/LPF970915/H700Android/issues/1)、[#4 启动](https://github.com/LPF970915/H700Android/issues/4)、[#11 镜像获取](https://github.com/LPF970915/H700Android/issues/11) 可用作回归线索。社区 [patch8](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch8) 与[其问题记录](https://github.com/leisurehuang/H700Android/issues?q=is%3Aissue)单独归档。借鉴时保留来源、适用板型、授权、默认权限、依赖和回退差异，逐项在本项目 `user` 镜像重验。社区作者的成功记录不能直接填进 RC1 表格。

- [正式发行页](https://github.com/LPF970915/H700Android/releases/tag/v0.0.4)附件是指南和校验资料。官方镜像见[下载页](PUBLIC_DOWNLOADS.md)和[维护者提供的海外入口](https://github.com/LPF970915/H700Android/issues/2#issuecomment-7077766106)。本轮未从网盘重下、校验或测试不同地区可达性。
- 按[现有内核分析](KERNEL_AND_DEVICE_TREE.md)，0.0.1 和 0.0.4 的 4.9.170 配置相同，Image 有 4,228 个字节位置不同，集中在四处面板修改区域。[检查工具](../tools/release/inspect_h700_boot.py)仅适用于指定旧包，不能据此证明 RC1 的内核可由源码重建。
- 可复用此前的[逐条反馈和回复草稿](GITHUB_FEEDBACK_REVIEW_20261226.md)、[证据附录](GITHUB_FEEDBACK_EVIDENCE_20261226.md)。当前清单数量和版本以本次复核为准。

## 七、安全、维护和本地构建环境

### 系统与分发

1. **安全基线。** 本轮读到 `ro.build.version.security_patch=2019-12-05`，vendor 补丁字段为空。系统标识 `user`、`ro.secure=1`、`ro.adb.secure=1`、`ro.debuggable=0`，两个 ADB TCP 端口属性均为 `-1`。这些静态值无法证明运行时全部服务状态、补丁覆盖或不存在已知风险。建议定位为游戏测试设备，避免把敏感账号和重要数据作为测试负载。按系统、内核、BSP 和 WebView 分开记录已回补项，日期只随实际验证更新。[Android 安全公告说明](https://source.android.com/docs/security/bulletin/asb-overview)
2. **签名与信任。** 本包标记为 `dev-keys`。仅凭该字段不能断定使用了公开测试私钥、开启了 Root 或应用未签名。发布前核对平台、系统应用、WebView 和更新证书的公开指纹及变更历史，保留私钥离线恢复能力。换签前验证共享 UID、已安装包、应用数据及回退。镜像哈希供用户校验内容，另需可信发布渠道或独立签名来确认来源。[AOSP 发布签名说明](https://source.android.com/docs/core/ota/sign_builds)
3. **组件来源。** 在[现有第三方说明](THIRD_PARTY_INPUTS.md)上增加每版组件表，包含基础包、AT4K、Leanback、WebView、Mali/GLES、媒体库、RTL 模块与固件的版本、哈希、来源、许可通知、分发条件和替换办法。区分已提供源码、需要外部取得、仅能核对二进制三类。
4. **隐私与可恢复性。** 支持工单默认只留版本、机型、现象、步骤、匿名计数和局部截图。移除主机名、设备标识、地址、账号和个人文件名。保留原卡用于回退，升级或写卡路径与只读诊断分开，不能依赖先清数据才能定位故障。

### 主机、空间和文档

- [12 月 29 日空间记录](STORAGE_REVIEW_20261229.md)显示 Linux 内部已清理 63.50 GiB，Ubuntu 虚拟盘实际由 285.09 降至 189.73 GiB，释放 95.36 GiB。两数不可相加。保留 `H700_Android_Example`、本地保全目录、签名、上游归档、WSL 依赖、候选包、combo2 和失败夹具。`out/soong/.intermediates` 的 46.36 GiB 中仍有被引用文件。若再考虑空间，先为 7.10 GiB 的 `symbols` 建立对应版本和恢复证明。
- **旧版恢复有缺口。** [11 月清理的复核结果](STORAGE_REVIEW_20261229.md)显示，v5i 压缩镜像与 native35 的 3 份大型分区文件已从原路径移除。原镜像能否逐字节还原尚未确认。364 份冻结源码验证成功只说明这批源文件完整。RC1 合包不依赖这 4 个旧文件，仍需保留余下的恢复材料。
- 后续构建继续走 [PowerShell 入口](../tools/build_h700_low_pressure.ps1) 的 `-Execute` 模式，合计至多单核、CPU 0–1、`-j1`、6 GiB 内存、512 MiB 交换、nice 19。反馈目标另有[单核 10% 短周期限额和主机保护](FEEDBACK_BUILD_GUARD_20261228.md)。全机 80% 是额外上限，沿用更严格的现有停止条件。本轮镜像读取采用单核低优先级、分段观察，采样未超过 80%。无法读取主板实时电压，未更改供电设置。
- [构建状态页](PUBLIC_BUILD_STATUS.md)同时出现“17 项”和“16 组”公共工具测试。建议按日期、平台、脚本和版本输出结果，历史记录不回写。旧 Test5、Test6 说明中有失效的历史引用，补归档指向即可。下一版中英文首页、发行页和首启表统一从版本清单产生，尤其把 0.0.4 五组与 RC1 六组分开。

## 八、本轮复核的测试范围

Windows 上分批选跑 100 项 Python 用例，99 项通过。再用 Ubuntu 的原生文件权限和 `/bin/sh` 跑 74 项，全部通过。两轮重叠 71 项。Windows 额外覆盖 29 项导航逻辑，Ubuntu 额外覆盖 3 项公共工具。未跑全仓所有历史测试。

| 入口 | Windows | Ubuntu | 具体覆盖 |
| --- | ---: | ---: | --- |
| [公共构建单元测试](../tools/public_build/test_public_build.py) | 13/14 | 17/17 | 输入清单、复制依赖、权限、摇杆、签名后键盘校验、收据绑定、归档替换和拼装 |
| [扩容脚本测试](../tools/source64/storage/test_grow_userdata.py) | 4/4 | 4/4 | 每轮用普通文件及模拟助手调用脚本 99 次，覆盖重复启动、内核刷新、极小尾组与失败退出。未触发真实重启 |
| [选机参考模型](../tools/boot_selector/test_reference_model.py) | 12/12 | 12/12 | 主机逻辑，不能替代六组真实面板 |
| [下载校验](../tools/release/test_check_download.py)、[USB](../tools/release/test_feedback_usb.py)、[截屏行检测](../tools/release/test_feedback_screencap_rows.py) | 16/16 | 16/16 | 分别为 11、2、3 项 |
| [显示](../tools/release/test_feedback_display_readout.py)、[帧](../tools/release/test_feedback_frame_readout.py)、[无线](../tools/release/test_feedback_radio_readout.py)、[启动](../tools/release/test_feedback_boot_readout.py)诊断解析 | 25/25 | 25/25 | 分别为 6、4、8、7 项，均为离线夹具 |
| [设置导航测试](../tools/settings_nav_probe) | 29/29 | 未选跑 | 分类、页面身份、被动重试、串口标记和探测逻辑。隔离外部调用，无真实串口或网络连接 |

- Windows 异常在 `test_prepared_tree_rejects_manifest_change`。临时文件设置 `0644` 后读取为 `0666`，在[准备记录核对](../tools/public_build/record_build.py)阶段被拒。Ubuntu 原测试通过，保留 Linux 权限约束。Windows 的 shell 测试使用 Git Bash，必要时在测试进程内适配解释器与 LF，未改源码。
- Ubuntu 使用 Python 3.12.3，项目目录只读，模拟数据写入隔离临时目录。限额为单核的 10%，观察到该轮全机 CPU 采样峰值 31.5%。测试均通过后进程退出。另跑的[主机保护测试](../tools/test_h700_host_guard.ps1)通过，不计入 Python 数量。
- [公共清单验证器](../tools/public_build/validate_manifest.py)通过，清单 SHA-256 为 `ed45e5007d28ee7e7902617a473b6eb2e5ee32e94fc9c7dc310c12d1ec29b0af`。**公开工具的 17 项全过，真实底包仍会被拒绝。** 当前测试分别覆盖错误镜像被拒和正确替换脚本被写入，遗漏了指定旧镜像与新版仓库脚本共同通过提取的路径。

<details>
<summary>用修复前的快照重现单哈希冲突（只读，无需镜像）</summary>

仅在 `pre-stage1-20261229.zip` 的独立还原目录中用 Python 3 运行以下片段。旧版清单只应打印一条 `grow/grow-userdata.sh`。第二版清单已经分开原件和替换件，请改用[现行检查命令](H700_STAGE1_RECOVERY_20261229.md)。

```python
import hashlib
import json
from pathlib import Path

spec = json.loads(Path("build-support/public/boot-sources.json").read_bytes())
for entry in spec["files"]:
    path = Path(entry["repository_path"])
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != entry["sha256"]:
        print(entry["archive_name"], entry["sha256"], actual)
```

</details>

### 怎样填写验收表

[CSV](H700_RC1_MATRIX_20261229.csv)中每个机型一行，包含选机、面板、旋转、摇杆、翻盖、蓝牙配置和分项实测格。以**同一包、同一实际机型与批次、同一张卡、同一轮测试**为一行。换卡或换批次先复制空白行，换包另存新表并记录实际版本和压缩包摘要。已有 combo1 结果不预填。

- 状态只用“待测、通过、失败、受阻、不适用”。没有实机或外设填待测，首屏不可读导致后续无法操作填受阻。两个关闭蓝牙的配置仍须通过“禁用负测”。总体栏人工判定，不能把未测项目算成已通过。
- 填卡的实际字节数、首启到桌面的秒数、数据区 GiB、最早异常阶段和复现次数。容量来自系统还是文件系统、是否已解锁、是否插 TF2、音视频样本和外设类型记在备注。个人测试资料另存本地，提交仅用脱敏摘要。
- 如需开发者辅助诊断，先核对授权目标、版本和连接方式，再选用[启动](../tools/release/feedback_boot_readout.sh)、[无线](../tools/release/feedback_radio_readout.sh)、[显示](../tools/release/feedback_display_readout.sh)和[帧统计](../tools/release/feedback_frame_readout.sh)工具。日志可能截断，Resolver 计数还可能来自其他场景。缺失或 `?` 记未知，以实拍、真实传输或实听作补充。

## 九、迭代与放行建议

| 阶段 | 最小交付 | 遇到问题时 |
| --- | --- | --- |
| 现在，保留 RC1 | 固定原包摘要、39 项输入和外部依赖清单，记录 SP 首轮结果。同步修公共提取器的双重来源校验 | 单独保留可复现的失败材料。仅修构建工具且不改变镜像时可继续用原包测试 |
| 下一次改动 | 依据复现证据选择一个最影响使用的问题，每次只动一个子系统。先补失败用例，再比较修复前后 | 影响分区、首启、显示、HOME 或 USB 的改动要重新做相关首启和二启。若镜像内容改变，给新候选独立版本、摘要和表格 |
| 扩大测试 | 每个试屏组至少一台优先走完整启动，逐一补齐十二个 ID 的型号差异与负测，再补大卡、休眠和无线共存 | 明列未测机型、批次和未通过功能。疑似数据丢失、错误写盘、首屏不可操作时暂停相关范围，不引导反复写卡 |
| 发布前 | 版本、文件名、内外校验、签名、输入、下载渠道、首启说明、已知问题和回退方式全部对应同一份包 | 公开构建和本地镜像独立写明。没有干净构建证据不承诺完整复现，缺少实测不写全机型通过 |

**建议先改的代码**为公开构建的启动脚本双来源校验和回归用例。**建议先收集的实机证据**为 RG35XX SP 的 64 GB 冷启动视频、解锁后 MTP 往返校验、第二次启动容量和蓝牙手柄结果。这两项可以并行推进，均不需要改变现有候选镜像。
