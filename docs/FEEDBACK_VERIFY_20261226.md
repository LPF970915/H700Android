# 2026-12-26 反馈修复离线验证记录

> 2026-12-27 更新。本轮 RG35XX SP 上机请用[单一合并镜像与首测步骤](FEEDBACK_COMBO_20261227.md)。下文保留 12 月 26 日的单项范围与结论。

本次以 [0.0.4 官方发行记录](../build-support/releases/0.0.4.json)为母包，在本机增量构建 Android 10 `user` 组件。记录按 UTC 日期归档。**八个镜像均未发布、未上机，也未经全源码重编验证。** 没有写卡、连接掌机或调整现有系统。正式包、独立启动试验、单项实验的结论不能互换。

[机型、测试步骤与回退](FEEDBACK_TEST_20261226.md) · [逐条反馈](GITHUB_FEEDBACK_REVIEW_20261226.md) · [公开构建的适用范围](PUBLIC_BUILD_STATUS.md) · [压缩包、解压镜像与分区校验清单](../build-support/validation/feedback-20261226.json)

## 本次文件

表中省略号代表 `ROC_OS_ARM64_ver0.0.4-feedback-test1`。哈希针对**下载文件本身**。八个镜像解压均为 **32,434,554,368 字节**。这些值标识本次产物，不能保证重新创建文件系统或更换签名后逐字节相同。

| 用途 | 文件 | 字节 | SHA-256 |
| --- | --- | ---: | --- |
| 通用候选 | `….img.gz` | 735,553,909 | `8a94669b45af34d7bd2b0944604802b1422afe2a2493474c6e883877cd1f6aa0` |
| RG28XX 首屏 | `…-rg28xx-menu.img.gz` | 735,553,993 | `3128f7b73ed7057118b8deb4a81ea6ef0528b595b859cc4d230c85b86f5eee66` |
| 视频解码 | `…-media1.img.gz` | 735,634,440 | `d557d3d421b0967fb3b374c92dc0ddb09e454e48e13a9258e375e92c268c28b4` |
| WebView | `…-webview1.img.gz` | 830,320,951 | `44bd560bc669b435a26180b2dde23858b5aac774f8d21e6788fd32a4115ed3b0` |
| HDMI 音频 | `…-hdmi1.img.gz` | 735,592,177 | `049b8b8ac73670e3fe952564d21065e6ed177a72e7c2c472b894b401f839ea9c` |
| RG35XX Plus 蓝牙 | `…-btplus1.img.gz` | 740,183,811 | `600ed83cce7c16f1409a42ba837e6a5b41a6123b5920cab2b5e5f4d8947188e2` |
| 关机充电 | `…-charger1.img.gz` | 735,539,746 | `3cb08203b372a57ccaae2df0c74cea4ce42ae1d073096bc1210ff5eea8b649c0` |
| 俄语键盘 | `…-ruime1.img.gz` | 735,538,063 | `da8c770b1cc0c71aef4af6e67b896dde132a450ee5625d440e5ef84191f40ac3` |
| 离线验机 APK | `ROC_OfflineCheck_1.0.apk` | 950,791 | `a0c1d3e8370de13ce543eb239181e83836086a95e4aeeadaa6169acb40ad5db7` |

[只读校验脚本](../tools/release/check_download.py)只需要可信仓库和 Python 3.11 以上版本。从仓库根目录执行，例如将文件名替换为实际路径。它按原文件名查仓库清单；不使用下载目录附带的校验文件，不访问存储卡。`--full` 会先验证压缩包，再分块解压到内存计算原始哈希，不落盘。也可直接检查已解压的 `.img`。`--capacity-bytes` 是可选的整卡可用字节数，不能填设备路径。容量足够不代表卡的质量或实机兼容性。

```powershell
python tools/release/check_download.py ROC_OS_ARM64_ver0.0.4-feedback-test1-rg28xx-menu.img.gz --full
python tools/release/check_download.py ROC_OS_ARM64_ver0.0.4.img.gz --capacity-bytes 32000000000
python tools/release/test_check_download.py
```

第二条是容量失败示例，差 434,554,368 字节，退出码为 1。请勿截断、重命名未知包或覆盖原卡。

本机复核结果为正式母包与八个候选的压缩和解压哈希均匹配，验机 APK 的文件哈希也匹配。Windows 与 WSL 各运行 7 组工具测试，覆盖截断、过长、内容错误、未知文件、容量边界和分区范围；WSL 另覆盖符号链接拒绝。这里的母包来自工作站，未验证海外网盘下载线路。

## 镜像层复核

- 官方母包 `4a4e9fd4e980b7d9effd3d23f4d423bedd8a615705de3175d6bb333b4df0e53e`，解压后 `f71c6ada45033c9b57f1de1f3d0c536847c9df21f585378a89ab6bad42862fe4`。与[原始逐段记录](baselines/roc-os-004-20261122/verify-result.json)对齐。保留原始布局、内核与早期引导程序。
- [封装器](../tools/release/feedback_image.py)比较隔离副本中每个文件的增删改，检查替换文件的属主、权限、SELinux 标签和 APK 签名。通用包更换 system 7 项、vendor 1 项，去掉对应的 7 项过期预编译文件。新建空 userdata，使用引导工具的文件测试模式校验。保留 `user`、非调试、ADB 授权、禁用网络 ADB 等属性，不携带已授权主机。
- [独立回读](../tools/release/feedback_review.py)从实际 gzip 重新顺序读取，检查长度、整卡哈希、主备 GPT、前缀、system、vendor 和 userdata。数据根目录仅 `.`、`..`、`lost+found`。再从该副本检查 DEX、签名、USB 脚本、方向属性消费者、supplicant 域和可执行文件，并用其中的 ARM64 程序重放菜单与临时预选。
- 逐段对照通用包。RG28XX 专用包只变更启动前缀中的两项临时预选和对应 CRC。WebView、俄语键盘只变更 system。视频、HDMI、蓝牙和关机充电各自变更 system、vendor。全部沿用相同的空 userdata 和备份 GPT。**它们是并列实验**，没有叠加安装顺序。
- 从八份复核副本检查导航 2.4、翻盖 1.3 的实际 APK 和预编译状态，另从各自的 system 分区通过 `debugfs` 回读键盘 APK 及校验文件。七份沿用原键盘，只有 `-ruime1` 更换，八份拼音词库一致。

## 通用测试覆盖

| 对象 | 已运行的检查 | 不能据此确认 |
| --- | --- | --- |
| RG28XX | 20 项模拟画布检查，完整对照 307,200 像素，覆盖错误旋转、尺寸、步幅和边界。实际 ARM64 状态工具在普通文件中写入 `roc_next_model=rg28xx` 与 `roc_next_start=2`，清除后恢复原字节。两个重定位地址复核均进入该组菜单 | 真实屏幕时序、物理扫描、实际行跨度、Android 合成与最终方向 |
| 十二机型 | 六组选择器 157 个操作用例、228 个启动钩子场景、12 个默认保存、72 次预选回读、6 个违规预选。原生自检 927,038 项，超时 63 项、救援 5,235 项。早期路由 88 项，最终交接 28 个正例、2 个反例，两个地址共 60 次内核入口检查 | 真实按键、冷启动、救援可靠性与面板批次。2025 仍借用 Plus 配置 |
| Wi-Fi、桌面、首启 | 30 项 RSN、3 项 supplicant 构建条件、12 项桌面、9 项策略、27 项首启模拟。API 29 编译，重编 176 个客户端对象、8 个 HIDL 对象及 1 个 Realtek 对象。验证两份 APK 平台签名、三份 DEX 校验字段 | 混合网络关联、热重启 SDIO、首次桌面和授权状态、系统服务运行 |
| USB | 三种组合、9 种状态转换和 5 个故意改坏的配置。先设置 PID 再绑定，ADB、MTP、组合分别使用 `4ee7`、`4ee1`、`4ee2` | 主机驱动、锁屏状态、双向文件校验与再次枚举，不含 OTG |
| 输入 | 翻盖配置 656 项，状态机 3,613 项。三组既有导航测试，另有轴 79、服务片段 32、恢复 58、按键导航 163、封装 73 项。量产摇杆模块哈希与 vendor 脚本、ramdisk 对照 | 实体摇杆、扳机、盖传感器及休眠恢复 |

### RG28XX 面板上电和引导交接

- [面板复核](../tools/release/check_feedback_panel.py)匹配候选中的最终 U-Boot、内核和两份保留 ELF 的 SHA-256，并在各自镜像内逐段核对用于定位的代码和数据。模拟两种加载地址、十个配置和两种面板分支，共 80 次事件序列比对。另有 8 次参数读取失败或配置越界、2 次故意改变事件的反例。
- RG28XX 对应面板配置 5。U-Boot 的外层初始化运行 8 次，两种模拟电平均未读取 PE6。内核分别传入 `old`、`boe` 或不传分支，含重定位和两种复位映射共运行 12 次，模拟 PI14 输出依次为高、低、高。两个分支的指令、数据与等待共 253 项，摘要均为 `16737826b3f220410c78a6466cb91a295a65cde7823e953a20dfef32b4b9828e`。计入复位等待共 256 项。
- 对照[KNULLI 的 RG28XX DTS](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg28xx/boot_package/rg28xx.dts)，在候选控制树上应用已核实的机型覆盖值。LCD 的 5 组控制脚依次为 PI9、PI10、PI8、PI14、PI15，RGB24 的 PD0–PD27 活动与休眠配置相同。LCD 节点差别是驱动名和本机的 `roc_panel_profile=5`。参考树用 `fog_fj035fhd05_v1`，候选保留 `rg34xxsp_v1` 并按机型分派。显示节点另有 `hdmi_mode_check` 差异。参考 DTS 的 SHA-256 为 `0f40677ff8a4440af8e105b2be433b1aec0e04258cbc0c53c4f05f7c458698dd`，同目录 U-Boot 与记录初始化事件所用文件的哈希一致。上述核对不能判断实物的面板批次和电气连接。
- [最终交接](../tools/boot_selector/twelve_model/verify_final_handoff.py)执行 U-Boot 的 `android_image_get_kernel`，含启动镜像头追加的 51 字节参数和分隔空格。模拟身份下，30 条最终命令行长 782 至 788 字节，均低于 2,048 字节上限，11 个 `androidboot.roc_*` 参数各出现一次。环境里先有 `selinux=0`，镜像头随后追加 `selinux=1 enforcing=1 androidboot.selinux=enforcing`。按该内核的实际分词、解析及相关回调执行后，启用和强制两项均为 1。跳过无关回调，未启动 Linux，不能用这个结果证明运行时状态。本轮未改这组参数。

### 内核怎样决定 RG28XX 的行宽

[内核检查](../tools/release/check_feedback_kernel.py)使用 0.0.4 原始 ARM64 Image 和 28 次有效交接的最终设备树字段。在隔离内存里运行 `disp_probe` 读取 fb0 的片段、`disp_lcd_init` 的时序读取阶段，以及 `fb_init`、`display_fb_request` 的相关路径。模拟 OF 属性查询、单个 LCD 管理器、内存分配与注册，跳过开机图，在实际 DMA 和图层提交前停止。

RG28XX 正常配置下，可见 480×640、虚拟 480×1280、每像素 32 位、每行 1,920 字节。源裁切与目标窗口均为 480×640。LCD 时序为 24 MHz，水平 586、垂直 686，水平及垂直的前后沿分别为 50/50 与 20/20，同步脉宽均为 6。用四组宽高和三种 LCD 返回情况做 12 次比较，得到下表。

| 模拟 LCD 返回 | 原版宽高皆为 0 或其中任意一项为 0 | 候选明确指定两项 | 两种配置的目标窗口 |
| --- | --- | --- | --- |
| 从机型参数正常得到 480×640 | 480×640，每行 1,920 字节 | 480×640，每行 1,920 字节 | 480×640 |
| 错误返回 640×480 | 640×480，每行 2,560 字节 | 480×640，每行 1,920 字节 | 640×480 |
| 获取不到分辨率 | 800×480，每行 3,200 字节 | 480×640，每行 1,920 字节 | 800×480 |

**结论**　正常上报时，两种写法结果相同。显式宽高能稳定异常路径下的源缓冲，目标窗口仍受显示驱动返回值影响。不能据此认定原版的两个零值引发了 [#9](https://github.com/LPF970915/H700Android/issues/9)。

### 显示控制器的时序写入

继续用相同内核的 `tcon0_cfg` 和 `tcon_get_timing`，将寄存器地址指向隔离内存。12 款机型各测两遍，共 24 次。一遍从零开始，另一遍先放入不同方向的寄存器内容。RG28XX 的对照是 RG35XX H，其余机型的对照是 RG28XX。检查有效区域、消隐及同步参数、时钟相位、同步极性和 FRM 使能位。停用 FRM 时旧抖动表的种子可以保留，测试没有要求整块寄存器归零。

RG28XX 两次写出的四个时序字均为 `01df027f 02490037 055c0019 00050005`。该内核用宽高各减 1 编码有效区域，读回 479、639 对应 480×640。相位和极性均为 0，FRM 关闭。此测试只核对代码会写哪些值，没有访问硬件寄存器，也没有验证启动时会否跳过初始化、实际像素时钟或物理接线。

### 摇杆和基础按键

- [配套检查](../tools/public_build/check_axes.py)从实际 0.0.1、0.0.4 压缩包以及八份回读的 boot、vendor 分区核对启动调用和文件哈希。0.0.1 使用 RG34XX SP 组合，0.0.4 及本次八份候选使用十二机型组合。两者均在 Android 启动前按条件加载，旧 Android 自启服务已停用。
- [脚本测试](../tools/input_profiles/test_loaders.py)使用候选中哈希匹配的 ARM64 BusyBox 和早期脚本，另独立检查 vendor 脚本。45 项覆盖 12 款机型的两条路径、缺失或重复参数、型号不符、内核版本错误、模块损坏、重复加载和驱动拒绝等。RG28XX 不请求附加摇杆。所有 `insmod` 请求均被拦截，没有加载内核模块，未对设备或交换空间执行操作。

### RG28XX 旋转与裁切

[显示检查](../tools/release/check_feedback_display.py)从八个镜像各自的回读目录取出 `hwcomposer.cupid.so`、`libsurfaceflinger.so`、`libSurfaceFlingerProp.so` 和 `libui.so`。根据原构建符号定位函数，匹配四份文件的 SHA-256 后在 Unicorn 2.1.4 中执行它们的 ARM64 指令。每份回读都从启动前缀中抽取内核和控制树，按已核对的机型表重建 12 组显示输入。将内核生成的 40 个 32 位字段用作模拟 `FBIOGET_VSCREENINFO` 的返回值。分配器、显示器状态和合成输出接口由测试提供，方向按镜像中的 init 规则传入。每包均通过下列检查。

- 对照保留的 Android 10 `system/core/init/init.cpp`、`action.cpp` 和系统 `init.rc`，内核参数先导入 `ro.boot.*`，再加载规则、触发 `early-init`，随后启动 core 类服务。候选仅在 `ro.boot.roc_model=rg28xx` 时设置 `ORIENTATION_90`。八份回读中检查属性类型，并逐个扫描 system 与 vendor 的常规 `.prop`、`.rc` 文件，没有其他静态赋值抢占该只读属性。执行实际方向属性读取和枚举解析代码，覆盖 0°、90°、180°、270° 四个枚举及缺失值、错误字符串 `90` 两个回退用例。属性服务和 configstore 的默认返回值由测试提供。
- 十二款机型各检查系统初始投影和显式传入逻辑尺寸，共 24 项。RG28XX 的模拟 `FBIOGET_VSCREENINFO` 返回 480×640，HWC 读取到相同尺寸和完整裁切范围。主屏安装方向为 90°、Android 逻辑旋转为 0° 时，SurfaceFlinger 给出 640×480 逻辑区域和 480×640 物理裁切范围，无额外过滤。应用实际矩阵后，307,200 个像素中心逐一对应到菜单旋转测试中的位置，未发现重复、缺失或越界。
- 模拟一个外接屏，确认主屏的安装方向未传给它。另测 6 个反例，含打开或读取失败、未旋转、方向反转、叠加 90°、错误上报 640×480。其中多转一次的裁切左边界为 −160，不能用第二层全局旋转补救。
- 上述检查只运行了驱动和系统库中的部分代码，未执行真实 init 或面板扫描。仍需从故障机确认实际 `fb0`、行跨度、输出窗口、安装方向和画面。

另外对比了八份回读中的属性上下文和预编译 SELinux 策略。`ro.boot.roc_*` 匹配 `exported2_default_prop`，主屏方向匹配 `exported_default_prop`。八份策略 SHA-256 相同，均为 `93f36e0189c8a81be2d850e437c91b88b1704548729fc2ba737f0c8362b5c546`。通过[用户空间的策略查询](../tools/release/feedback_additions.py)，确认这份策略允许 init 读取机型并设置方向，允许 SurfaceFlinger 读取方向。普通 shell 可读两项属性，不能设置方向。这是对候选策略文件的离线查询，不足以确认实机使用了哪份策略或属性值。

两项额外反例分别在隔离副本的 `build.prop` 和 init 规则中提前写入冲突方向，检查均拒绝通过。RG28XX 专用包还从 gzip 重新解压并执行了一次包含上述内核帧缓冲和显示检查的完整独立回读，压缩包、原始镜像和各区段哈希不变。

### 可选的只读检查

[只读脚本](../tools/release/feedback_display_readout.sh)的[六组模拟用例](../tools/release/test_feedback_display_readout.py)分别在 Windows Git Bash、Linux dash、Linux bash，以及从候选提取的 Android 10 ARM64 mksh 和动态链接器下通过。最后一组通过 QEMU 执行。系统属性、sysfs 和 `wm size` 均为模拟数据。测试覆盖缺失字段、异常文本、未知机型和不应输出的内容。没有从掌机取值。字段和复测方法见[测试说明](FEEDBACK_TEST_20261226.md)。

## 六个实验与工具

| 实验 | 已运行的检查 | 先保留的疑点 |
| --- | --- | --- |
| [媒体](../tools/release/check_feedback_media.py) | 3 种错误 ELF 位数在 system 与 vendor 共 6 处。核对 32 位 OMX 依赖、64 位替换库、原软件列表与 Cedar 权限。拒绝 10 个错误配置 | 默认解码路径、硬件负载、拖动和长播 |
| [WebView](../tools/release/check_feedback_webview.py) | [原版 Cromite SystemWebView](https://github.com/uazo/cromite/releases/tag/v153.0.8010.37-11507ac1061b5ea227806f5e84db5a57df6ccf6a) 153.0.8010.37，包名 `com.android.webview`。核对原证书、双 ABI、未压缩库偏移和依赖、提供方配置，拒绝 7 种异常 | 和 74 的签名不同，只试空数据。实际提供方、崩溃、内存、更新与应用兼容性待测 |
| [HDMI](../tools/release/check_feedback_hdmi.py) | 核对两个设备树、音频卡名、重编服务并对照 6,077 个类。覆盖 5,184 种局部事件和 640 个错误事件，含拔出、重复、耳机互不覆盖 | 实际卡号、热插拔事件、扬声器恢复与声音输出 |
| [蓝牙](../tools/release/check_feedback_bt.py) | 仅 Plus 开启。12 个机型、9 个反例、15 项策略检查、6 次模拟，核对合并后的 VINTF、ELF 依赖、APK 签名、UART1/H5、固件和配置 | 电源节点路径是推断。没有确认 rfkill 编号、串口响应、配对、音频、休眠或 Wi-Fi 共存 |
| [关机充电](../tools/release/check_feedback_charger.py) | 单一服务、原程序、5 项策略、6 个反例。ARM64 下运行原动画解析器及 minui，读过 0 至 100 的 101 个电量值、6 幅动画和未知帧 | 关机接电引导、实际充电、面板亮灭。未改充电控制逻辑 |
| [俄语输入](../tools/release/check_feedback_ime.py) | 334 项 Java 检查，涵盖 33 个字母、大小写、符号、受限输入框、语言偏好、词库延迟和翻页。核对真实 XML、签名、词库、DEX 和旧预编译文件。用两份已签名 APK 测试 Kati 与 Ninja 的校验文件重建以及过期值拒绝 | 实体按键、焦点、候选栏宽度、界面翻译覆盖与重启保留。英语、俄语界面与键盘切换分开验收 |

[独立工具](../tools/release/build_feedback_probe.py)使用普通临时测试证书。APK 自身未装到掌机。核对无申请权限、资源和视频哈希，并在主机解码三段各 121 帧。主机解码没有使用掌机硬件。重建会使用新证书，校验值会变化。

## 维护者在原工作站复查

需要原版 0.0.4、保留的 Android 10 `user` 编译中间件、原测试输入及本地工具链。重签组件另需原签名材料。这些不随 Git 或本记录分发。完整公共构建走[独立入口](PUBLIC_BUILD.md)，其 0.0.1 启动资产无法直接复现本次六组菜单。通用包封装时公共清单哈希为 `73f50075333445acfc88d0596098fcbfcb49955aca07d1985a7d45f34ccddb28`。其后公开覆盖层补齐翻盖 1.3、俄语输入和按次生成键盘校验文件，见[当前清单](PUBLIC_BUILD_STATUS.md)。

`H700FeedbackTests` 将 7 项[下载工具测试](../tools/release/test_check_download.py)和 6 组显示诊断测试一起纳入回归。工作目录中，`android-tests.json` 记录用户空间和辅助工具结果，`kernel-checks.json` 记录命令行、帧缓冲和时序检查，`prefix-result.json` 记录启动前缀哈希、完整菜单和交接结果。单包复核结果见对应任务的 `verification.json`。仅在前缀哈希匹配时，才可把后跑的启动测试关联到原候选。

以下命令均从仓库根目录单独执行。构建经限压入口，单 CPU 总额、绑定 0–1、`-j1`、6 GiB RAM、512 MiB 交换、nice 19。每次新建独立工作目录，不重复执行历史准备脚本。验证已存在的测试包无需重打包。

```powershell
$build = '.\tools\build_h700_low_pressure.ps1'
$general = '8a94669b45af34d7bd2b0944604802b1422afe2a2493474c6e883877cd1f6aa0'
$portrait = '3128f7b73ed7057118b8deb4a81ea6ef0528b595b859cc4d230c85b86f5eee66'
& $build -Targets H700FeedbackTests -Execute
& $build -Targets H700FeedbackVerify -FeedbackSha256 $general -Execute
& $build -Targets H700FeedbackVerify -FeedbackSha256 $portrait -Execute
```

| 操作 | `-Targets` | `-FeedbackSha256` |
| --- | --- | --- |
| 单独重编通用 Android 组件，或重建完整测试包 | `H700FeedbackAndroid`、`H700FeedbackCandidate` | 不传。后者包含前者的步骤 |
| 从通用候选导出临时预选 | `H700FeedbackPortrait` | 实际通用包 gzip 哈希 |
| 单项实验 | `H700FeedbackMedia`、`H700FeedbackWebView`、`H700FeedbackHdmi`、`H700FeedbackBt`、`H700FeedbackCharger`、`H700FeedbackIme` | 均传实际通用包 gzip 哈希 |
| 单项独立复核 | 对应实验目标末尾加 `Verify`，例如 `H700FeedbackMediaVerify` | 对应实验包自己的 gzip 哈希 |
| 单独检查或编译配套输入 | `H700FeedbackChargerTests`、`H700FeedbackImeTests`、`H700FeedbackProbe` | 不传 |
| 蓝牙三组前置产物 | `H700FeedbackBtStack`、`H700FeedbackBtVendor`、`H700FeedbackBtApp` | 不传。打包只读取与锁定哈希相符的产物 |

WebView 用 `out/feedback-inputs-20261226/Cromite-v153-arm64_SystemWebView.apk`，SHA-256 为 `dcb233a86d58ca922f8aa08dd4216c9158450866286d727a1358e502e935baa3`。离线工具使用 [imageio-ffmpeg 0.6.0 的 Linux x86_64 wheel](https://files.pythonhosted.org/packages/a0/2d/43c8522a2038e9d0e7dbdf3a61195ecc31ca576fb1527a528c877e87d973/imageio_ffmpeg-0.6.0-py3-none-manylinux2014_x86_64.whl)，置于同一目录，SHA-256 为 `c7e46fcec401dd990405049d2e2f475e2b397779df2519b544b8aab515195282`。工具不自动下载这些输入。更换输入、重编后二进制哈希变化或旧版本残留时，应先核对差异，不应为让测试通过而跳过校验。
