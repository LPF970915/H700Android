# 公共构建与当前镜像验证状态

更新于 2026-12-29（北京时间）。正式版仍为 0.0.4，源自五组面板的 Test20。下列覆盖层和六组试屏实验都晚于该发行包。RG28XX 的[显示问题 #9](https://github.com/LPF970915/H700Android/issues/9) 仍待实机确认。

## 12 月 29 日第一阶段

本地工具已分开验证 0.0.1 引导归档里的旧扩容脚本和仓库里的新版本。四个脚本均检查归档路径、内容、属主、权限和唯一性。只有扩容脚本会换用新摘要。提取、准备、构建记录和打包共用源码、启动和外部输入三份清单的摘要。缺项或过期时停止，保留旧目录，在新位置重新准备。

指定 BSP 的环境脚本和两份旧 GCC 库使用相对链接，现仅兼容原路径及目标，仍会核对实际文件。详见[第一阶段恢复手册](H700_STAGE1_RECOVERY_20261229.md)。本次没有重编完整 Android 或改动现有 0.0.5 RC1，未验证新包实机表现。

已用真实 0.0.1 参考镜像提取 8 项输入，回读启动归档全部 507 个成员，并在临时 BSP 子集上写入、核对 1,774 个目标。另用恢复出的工程复验了 RC1 引导交接和面板分派。具体测试范围与限制见[本轮实际验证](H700_STAGE1_RECOVERY_20261229.md#6-本轮实际验证)。

## 公共 Android 覆盖层

| 项目 | 当前值 |
| --- | --- |
| 源码清单 | `build-support/public/source-manifest.json` |
| SHA-256 | `ed45e5007d28ee7e7902617a473b6eb2e5ee32e94fc9c7dc310c12d1ec29b0af` |
| 目标文件 | 1,774 |
| 仓库输入 | 641 |
| 参考镜像输入 | 8 |
| 基础源码输入 | 1,125 |
| 当前内容 | 0.0.4-community 用户空间、混合网络 WPA2、首启逐项重试、首次设置结束前指定 AT4K、解锁后默认 MTP、按 USB 功能切换 PID、按机型设置屏幕方向和翻盖策略、手柄俄语输入与按构建生成的键盘校验值 |
| 固定外部输入 | H616 Android 10 基础源码包与指定 0.0.1 H700 镜像 |

[2026-11-15 验证记录](../build-support/public/validation-20261115.json)保留当时的输入、公共工具和导航源码检查结果。其“未构建生产 framework／ART”等历史字段没有回写；后续生产构建、镜像与实测由各自新记录补充。

0.0.3 的源码版本、清单与工具核对见 [validation-20261117-003.json](../build-support/public/validation-20261117-003.json)。

## 本轮反馈修复

参见[分机型及单项实验步骤](FEEDBACK_TEST_20261226.md)、[离线验证与输入记录](FEEDBACK_VERIFY_20261226.md)、[combo1 实机记录](RG35XXSP_REGRESSION_20261227.md)、[combo2](FEEDBACK_COMBO2_20261228.md)与[0.0.5 RC1 发行说明](ROC_OS_0.0.5-rc1_20261228.md)。这些本地镜像均未发布。

- combo1 在 RG35XX SP 首次开机时出现过桌面选择器。combo2 在系统首次设置组件退出 HOME 候选后、结束界面前指定内置 AT4K，保留用户后续手动更改。公共清单包含相同的首次设置源码和权限配置。
- combo2 在内核报告的分区大小与目标一致后才扩容，处理极小的 ext4 末组。使用最终包的初始数据区和 ARM64 程序，在三个约 128 GB 的普通文件上通过首启与重进回放。该改动位于启动归档，公共 Android 覆盖层单独无法提供。真实大卡仍待验证。

- 公开构建已补齐 0.0.4 的翻盖服务 1.3。只有明确选中 RG34XX SP、RG35XX SP、RGSP，且启用翻盖标记、传感器可读时，服务才处理合盖。无机型和翻盖参数的老卡沿用原逻辑。此前公开源码仍用 1.1，只看旧输入配置。测试包直接沿用 0.0.4 已有的 1.3 APK。封装通用包时记录的旧清单为 `73f50075333445acfc88d0596098fcbfcb49955aca07d1985a7d45f34ccddb28`。校齐翻盖后又加入了输入法改动。
- 公开构建的 `ROCLeanbackChecksum` 根据**本次签名后的 APK** 生成校验文件。原清单固定官方 APK 的哈希，构建者换签后会导致首启跳过默认键盘设置。构建记录和打包工具现在分别检查产物目录和镜像内的实际文件。已运行构建规则的小型测试，尚未单独重编完整公开系统。
- 摇杆校验核对开机脚本和 vendor 的模块、辅助脚本、旧服务禁用状态。已对照 0.0.1 与 0.0.4 原包及八个候选的分区。公共打包入口只接受 0.0.1 组合。见[本地检查方法](PUBLIC_BUILD.md#7-生成可烧录整卡镜像)。
- 公开输入法增加俄语系统下的可选俄文布局。最初的单项实验中只有 `-ruime1` 带此改动，后续 combo1 和 combo2 均已合入。英文、俄文界面可用范围与输入法切换分开检查。
- [RG28XX 独立试屏](../tools/boot_selector/twelve_model/portrait_menu.py)及显式帧缓冲尺寸在[独立封装入口](../tools/release/build_feedback.py)生效。公共清单包含 Android 的方向规则，仍引用 0.0.1 启动资产，无法单靠覆盖层生成六组菜单。
- 按 USB 实际功能绑定不同的产品 ID，保留调试授权。combo1 在 RG35XX SP 上通过 Windows 枚举和 MTP 文件往返。combo2 将系统未设置的解锁后 USB 模式初始化为 MTP，仍需在新卡上实测拔插和锁屏后恢复。
- 已用保留的 Android 10 user 构建中间件重编 Wi-Fi 服务、supplicant、PermissionController 和首启应用。该次验证仅覆盖增量构建，独立全量编译和真机验收待做。

## 社区 patch3 移植

- H700 的 RTL8821CS 用户构建在客户端 supplicant 中关闭 SAE，仅对同时公布 PSK 和 SAE 的网络选择 WPA2。纯 WPA3 仍按 WPA3 显示，旧的 WPA3 保存项可能需要忘记后重新加入。感谢 leisurehuang 提供混合网络的实测与修复线索。[社区 patch3](https://github.com/leisurehuang/H700Android/releases/tag/v0.0.4-patch3)
- 首启优先选用系统内置的 AT4K，已经选定的桌面继续生效。导航服务与桌面的首次设置先于键盘校验，分别记录完成，避免后续重试覆盖已完成的设置。联网验证也在首启流程前段初始化，Vivo 探测作为备用端点，已有探测配置继续生效。
- 官方 0.0.4 的 supplicant 实际使用 `hal_wifi_supplicant_default`，该域已通过 `hal_wifi_supplicant` 获得降权能力。开关回弹仍需在官方 Enforcing 系统下捕获实际错误。蓝牙全栈仍需验证 UART、rfkill 和服务权限。Recovery 与保留数据升级暂缓，当前社区安装脚本使用包内哈希且可能从升级入口回退到整卡恢复。感谢 [gtr85566-coder 的 Recovery 项目](https://github.com/gtr85566-coder/rocosrg35xxhrecovery)。
- 本次覆盖层经过公开清单与工具测试、RSN 测试、supplicant 构建条件测试及首启桌面选择测试。完整 Android 编译和实机验收待完成。已发布的 0.0.4 镜像校验与源码身份见[发行记录](../build-support/releases/0.0.4.json)。

公共入口使用构建者自己的签名，重编 Android 用户空间并创建空 userdata；不导入作者镜像的诊断数据。步骤见 [PUBLIC_BUILD.md](PUBLIC_BUILD.md)。

## 已完成与仍待完成

| 范围 | 已有证明 | 边界 |
| --- | --- | --- |
| 仓库输入闭合 | 清单绑定覆盖目标和仓库输入的路径／大小／哈希；复制配方可核对 | 不等于完整编译 |
| 公共工具 | 17 项工具测试通过，准备／构建／打包收据绑定源码清单 | 独立环境完整重编仍待验证 |
| [0.0.5 RC1](ROC_OS_0.0.5-rc1_20261228.md) | 独立解包已核对压缩包和原始 IMG 摘要。相对 combo2 仅修改系统版本属性及注释 | 实机记录来自 combo1，combo2 与 RC1 实机结果待确认 |
| 公共导航源码 | Navigation18 状态机与 ViewRoot 实际源码 host/API 编译检查通过 | 硬件输入、时钟等主机边界显式模拟 |
| 作者生产构建 | 修复后的 framework、双 ABI ART、依赖 preopt 和 Navigation18 已实际构建，进入 Test6 并保留至 0.0.3 | 作者缓存链不同于干净环境公共重编 |
| ADC 摇杆修复 | 实际 C 的 38 个正向场景、6 个旧代码负控、1846 项检查及模块匹配核验通过；用户确认 Test11 的 RG35XX H 修复有效 | 单机反馈不能替代全型号验证 |
| 正式 0.0.4 镜像 | 以实测 Test20 为母包，修改两处版本数字，逐字节回读并校验 | 实机反馈来自维护者手头的机器 |
| 干净公开构建 | 公共指南和已知所需输入已提供 | 独立环境完整编译、打包及自编包实机验收尚未完成 |

生产 framework／ART 说明见[导航恢复修复](ROC_OS_NAVIGATION_RESUME_FIX_20261115.md)，ADC 实现见 [Test11 工程记录](ROC_OS_H700_ADC_CONTROL_REPAIR_TEST11_20261117.md)，本次正式封装见 [0.0.4 发行说明](ROC_OS_0.0.4_20261122.md)。

## 公开入口与正式镜像的范围

`tools/public_build/` 从指定 **0.0.1 提取 kernel、DTB、bootloader 和基础 ramdisk**，配合新编译的 Android 分区打包。后续的手动机型启动器、面板补丁、五组面板、交换空间和新摇杆模块已有公开源码，但尚未自动接成一个干净克隆的完整入口。

因此，公共指南生成的 `ROC_OS_ARM64_community.img.gz` 不等同于作者的 0.0.4 逐字镜像，也不能据此推断有完全相同的十二机型启动行为。组件与依赖关系见[源码地图](TEST10_SOURCE_MAP.md)。

独立重编全部 H700 启动组件仍需各组件对应版本、配置和完整流程。目前没有宣称所有 bootloader、kernel 或厂商二进制均由本项目从源码重编。大型源码、镜像和官方私钥不提交 Git。

## 可运行的轻量核对

在仓库根目录使用 Python 3.11+：

```sh
python3 -IBS tools/recovery/check_sources.py
python3 -IBS tools/recovery/test_recovery.py
python3 -IBS -m unittest discover -s tools/public_build
```

上面包含 13 个恢复测试和 26 个公共工具单元测试。Windows 会跳过仅适用于 POSIX 链接的用例。另有 1 个[真实镜像集成测试](PUBLIC_BUILD.md#4-提取必要输入生成自己的签名)，默认跳过，必须显式给出参考镜像，才能验证实际归档。后续仍需在独立的干净树中编译全部 Android 分区、整卡打包并上机验收。
