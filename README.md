# ROC OS · H700 Android 10

**为 H700 掌机适配的 Android 10，用实体按键操作没有触摸屏的安卓设备。**

[English](README.en.md) · [当前状态](docs/CURRENT_STATUS.md) · [下载与校验](docs/PUBLIC_DOWNLOADS.md) · [构建指南](docs/PUBLIC_BUILD.md)

**当前正式版 0.0.4 · 2026-11-22**。一张系统卡支持十二款 H700 掌机。首次开机默认进入 35XX H 组，音量键切换五组面板，十字键只在当前组内选机型。保存后，下次按电源直接进入 Android。

[各机型首次开机按键表](docs/H700_BOOT_GUIDE_0.0.4_zh-CN.md) · [0.0.4 发行说明](docs/ROC_OS_0.0.4_20261122.md) · [网盘与 SHA-256](docs/PUBLIC_DOWNLOADS.md)

## 当前功能

- 首次开机默认使用 35XX H 面板。五组菜单只显示本组机型，启动和保存前再次检查，避免选到其他面板的机型。
- 40XX V/H 单独一组，默认按 V 初始化。直板 34XX 和 34XX SP／RGSP 分开点屏，直板沿用实测有效的显示参数。开机 Logo 等比缩至 480×320。
- 手柄 A 键使用 Android 标准 BUTTON_A 映射，锁屏和屏幕键盘支持实体 A 确认。内置手柄增加数字 L2／R2 的 Android 扳机轴，系统附带手柄检测工具。
- 内置可用方向键操作的离线中文拼音输入法。USB0 默认以设备模式连接电脑，系统沿用 MTP 和已授权 ADB。

系统保留十字键导航、虚拟鼠标、翻盖服务、双 ABI 应用支持和默认 2 GiB TF1 交换空间。

## 源码与自行构建

仓库提供 H700 适配层、源码覆盖、构建与验证工具及公开工程记录；大型基础源码和镜像通过网盘获取。当前公共 Android 覆盖层含 **1,766 个目标、633 个仓库输入**，已包括 Navigation18 和 ViewRoot 导航保护。

真实生产构建已完成 framework、双 ABI ART 及依赖 preopt，其产物继续包含在 0.0.4。公共构建入口仍从指定 **0.0.1 提取 kernel、DTB、bootloader 和基础 ramdisk**。公共指南的 Android 用户空间重编范围与作者的增量整卡封装范围见[构建验证状态](docs/PUBLIC_BUILD_STATUS.md)；最新组件与依赖入口见[源码地图](docs/TEST10_SOURCE_MAP.md)。

- [公共构建指南](docs/PUBLIC_BUILD.md)
- [H616 基础源码来源](docs/H616_ANDROID10_PROVENANCE_20260902.md)
- [第三方来源与许可](docs/THIRD_PARTY_INPUTS.md)
- [历史版本记录](docs/HISTORY.md)与[工具分类](tools/README.md)

构建者使用自己的签名密钥；官方私钥、设备身份和原始运行日志不公开。仓库不提供游戏 ROM 或商业游戏资源，各第三方组件保留各自许可。

## 社区实测：Apple Silicon (Rosetta) 构建全流程已验证

2026-11-25 至 11-27，社区构建者在 **Apple M4 + OrbStack Rosetta x86_64 容器**（Ubuntu 24.04）上完成了公开构建流程的首次端到端实测：

- 全量构建成功（eng 图 80,351 步，-j8，约 12–20 小时），产物已在 **RG35XX Plus 实机启动运行**（`eng.root.20261125.194637`，自签 dev-keys）。
- 实机发现一项**公开流程关键缺陷**：0.0.1 引导资产的 `env` 不含 0.0.3+ 的 `roc_N_xxx` 面板 fdt 注入机制，产物在 RG35XX Plus 上必然黑屏；实机修复方式为以 **0.0.4 官方引导区（前 212 MiB）覆盖自编镜像头部**、保留自编 system/vendor 后启动成功。
- 共记录 **16 项公开指南未覆盖的环境差异与修复**（符号链接实体化、longan 并排放置、toybox/nsjail/cgroup 自检、dex2oatd Rosetta 溢出、manifest 三层锁同步、FAT 卷挂载写干扰等）。
- **蓝牙全栈打通（2026-11-28）**：RTL8821CS BT 经 uart1 H5 固件下载/HCI 初始化实测可用——真根因是 vendor lib 从不断言 RTS（芯片 CTS 接在 uart1 RTS 上，被禁止发送），配合 VINTF/特权应用/sepolicy 等 10 项用户态修复，全程零内核改动。详见实录第七节。

完整实录（含逐项修复、制品清单与哈希、实测性能、vendor CedarX 栈审计）见 [Rosetta 构建实录](docs/ROSETTA_BUILD_20261125.md)。

## 反馈

通过 [Issues](https://github.com/LPF970915/H700Android/issues) 提供机型、完整镜像文件名／哈希、触发步骤、是否刚熄屏或合盖，以及可用日志。请去除设备标识和账户、网络信息；重启后的暂时恢复不能独立证明故障已修复。
