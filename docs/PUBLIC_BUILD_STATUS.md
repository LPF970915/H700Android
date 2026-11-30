# 公共构建与当前镜像验证状态

更新于 2026-11-30。当前正式版 0.0.4 由实机验证的五面板 Test20 封装，主分支另有以下源码更新。

## 公共 Android 覆盖层

| 项目 | 当前值 |
| --- | --- |
| 源码清单 | `build-support/public/source-manifest.json` |
| SHA256 | `0eda9188965fab3b9d7f762e123f2d887a8a4b406090bbc22c9bf01a225e9e98` |
| 目标文件 | 1,769 |
| 仓库输入 | 636 |
| 参考镜像输入 | 8 |
| 基础源码输入 | 1,125 |
| 当前内容 | 0.0.4 用户空间、WPA2 混合网络兼容、首启桌面与控制器导航、联网探测默认值 |
| 固定外部输入 | H616 Android 10 基础源码包与指定 0.0.1 H700 镜像 |

[2026-11-15 验证记录](../build-support/public/validation-20261115.json)保留当时的输入、公共工具和导航源码检查结果。其“未构建生产 framework／ART”等历史字段没有回写；后续生产构建、镜像与实测由各自新记录补充。

0.0.3 的源码版本、清单与工具核对见 [validation-20261117-003.json](../build-support/public/validation-20261117-003.json)。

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
| 公共工具 | 11 项工具测试通过，准备／构建／打包收据绑定源码清单 | 不代表独立环境完整重编通过 |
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
python3 tools/public_build/validate_manifest.py
python3 tools/public_build/test_public_build.py
```

各项检查保留自己的证明范围。当前后续工作为新包和其他机型实测，以及干净公开构建流程的完整执行与移植；旧测试失败继续保留归档。
