# ROC OS 反馈核对记录与候选版验收表

2026-12-26 · [返回反馈总览](GITHUB_FEEDBACK_REVIEW_20261226.md) · [0.0.4 发行记录](../build-support/releases/0.0.4.json) · [源代码地图](TEST10_SOURCE_MAP.md)

这份记录将现场报告、文件内容、模拟结果和待做的真机试验分开。仅做只读核对和主机测试，没有操作掌机、写卡、提取用户数据、修改固件或向 GitHub 提交内容。下列待测项均为下一次验收建议。

本文保留[反馈盘点时的主线状态](https://github.com/LPF970915/H700Android/tree/389f2bc0743ee1c98501c78654bd997a355ba593)。后续改动见[分机型测试说明](FEEDBACK_TEST_20261226.md)和[离线验证记录](FEEDBACK_VERIFY_20261226.md)。

## 1　样本和检查范围

| 对象 | 方法与结果 | 结论范围 |
| --- | --- | --- |
| GitHub | 查询 [LPF970915/H700Android](https://github.com/LPF970915/H700Android) 全状态 Issue、PR 及评论，核对发布、提交与 [leisurehuang/H700Android](https://github.com/leisurehuang/H700Android) 的发布、Issue 和 PR | 截至盘点日的公开反馈。社区报告的设备结果沿用其原始范围 |
| 官方 0.0.4 | 本地 `ROC_OS_ARM64_ver0.0.4.img.gz`，735,536,681 字节，压缩包 SHA-256 为 `4a4e9fd4e980b7d9effd3d23f4d423bedd8a615705de3175d6bb333b4df0e53e`，匹配发行记录及 [#9](https://github.com/LPF970915/H700Android/issues/9) | 顺序读取 212 MiB 启动前缀及 system、vendor，逐段对照[发行校验记录](baselines/roc-os-004-20261122/verify-result.json)。未重算解压后整卡哈希，也没有重新下载网盘文件 |
| 0.0.1 参考包 | 本地压缩包及前缀 SHA-256 匹配 [external-inputs.json](../build-support/public/external-inputs.json)，比较 boot 内的 Image 和压缩配置 | 只用于内核和公共入口溯源 |
| 0.0.4 启动行为 | 比对 [Test20 记录](baselines/roc-os-004-20261122/test20-verify-result.json)、本地交接测试记录、实际 ramdisk 的脚本与二进制，再用 QEMU 运行该二进制的无硬件测试 | 复核的是引导交接结果和用户态绘图模拟，未启动实体 LCD 或 Android |
| [主线 389f2bc](https://github.com/LPF970915/H700Android/commit/389f2bc0743ee1c98501c78654bd997a355ba593) | [清单校验](../tools/public_build/validate_manifest.py)通过，1,769 项含仓库 636、基础源码 1,125、参考镜像 8。[公共工具测试](../tools/public_build/test_public_build.py) 11 项通过 | 仅证明本次检查覆盖的输入与逻辑。清单校验未核验所有外部文件内容 |
| Wi-Fi 与首启 | 本地专项测试覆盖 10 个 RSN 案例、H700 与对照各 5 个 HOME 案例、3 个 supplicant 构建条件。ProvisionReceiver 按 Android 29 系统 API 编译通过，有 bootstrap classpath 警告 | 专项用例来自本地测试材料，公共工具的 11 项不包含这些用例。未完整编译 Android，未验证真机网络、桌面与导航 |

**版本锁定。** 0.0.4 发行时的源码清单 SHA-256 是 `f29b3f0524eb5f8b89822c02dec74f45a6c1e302ff9276c6b4d6c75dfb0f0ee9`。盘点时的 [main 清单](https://github.com/LPF970915/H700Android/blob/389f2bc0743ee1c98501c78654bd997a355ba593/build-support/public/source-manifest.json) 是 `0eda9188965fab3b9d7f762e123f2d887a8a4b406090bbc22c9bf01a225e9e98`。重放历史验证时先固定版本，保留每次构建独立收据。

## 2　RG28XX 的三个故障观察点

[#9](https://github.com/LPF970915/H700Android/issues/9) 提供了三种观察。新卡的 35XX H 菜单看不清，指定 28XX 后的菜单仍折行，Android 能启动但出现重复及左右镜像画面。后两种现象意味着单改首屏入口仍可能留下故障。报告中关于 Android 忽略旋转的解释需要继续验证。

### 已核实的执行路径

1. [五组生成器](../tools/boot_selector/twelve_model/five_panel_menu.py)用每组首个成员作为音量键试屏代表。新卡从 `rg35xxh` 开始，音量减依次经过 `rg40xxv`、`rg34xxsp`、`rg34xx`、`rgcubexx` 再回到起点，音量加反向。28XX 仅为第一组的可选成员。**靠现有音量试屏循环到不了 28XX 原生竖屏配置。** 在菜单内移动光标也不会改变已初始化的面板。
2. [机型表](../tools/boot_selector/twelve_model/models.py)将 `rg28xx` 映射到 profile 5。[引导参数生成器](../tools/release/h700_manual_selector_twelve.py)和 Test20 的交接结果对应物理 480×640、逻辑 640×480、旋转 90°。交接记录包括 12 机型 × 两种内存偏移共 24 个正向用例及 2 个错误树对照，不能换算成 24 次真机启动。
3. 正式包 `grow/roc-selector-init.sh` 与生成器输出逐字节一致。[菜单脚本](../tools/boot_selector/twelve_model/selector_init_rescue.sh)依据当前 `androidboot.roc_model` 同时给菜单、加载画面传入 `--rotation 90`。[实际绘制](../tools/boot_selector/twelve_model/selector_rescue.c)检查逻辑尺寸、像素格式、偏移和行跨度，90° 路径把逻辑坐标映射为 `(width - 1 - y, x)`。参数是否符合真实 fb0 仍需现场数据。
4. 正式包内 `/system/etc/init/roc-model-display.rc` 与[仓库文件](../tools/boot_selector/twelve_model/roc-model-display.rc)相同。它在 `early-init` 根据 `ro.boot.roc_model=rg28xx` 设置 `ro.surface_flinger.primary_display_orientation=ORIENTATION_90`。两个 ABI 的 libsurfaceflinger 均有 `primary_display_orientation` 相关符号。仅搜索谁直接读取 `roc_rotation` 会漏掉这条机型触发路径。符号和文件的存在不能证明属性成功生效。
5. [KNULLI 的 RG28XX 参考 DTS](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg28xx/boot_package/rg28xx.dts)的 12 项 LCD 尺寸和时序值与 profile 5 对得上。值得实测的差异在于参考树显式给出 `fb0_width=480`、`fb0_height=640`，而官方基础树相应值为 0，profile 的 13 项覆盖未单独写这两个字段。两者 LCD 驱动名也不同。**0 可能走驱动推导，不能据此推断实际行宽。** 优先查最终 DT 和 fb0，避免整份替换参考树。

### 可以复现的模拟测试缺口

实测二进制 `grow/roc-boot-selector` 的 SHA-256 为 `35717b332c00b7794b70e31a664c737e37f5890f1b0f1095deb625eb1d974b12`。`--selftest` 返回通过，927,038 项检查，硬件 I/O 为 false。使用同一二进制在 QEMU 分别走完两个方向的试屏循环，均只经过上述五个代表。

下例仅对已从正式包只读取得的选择器副本运行。`selector` 指向已校验的 AArch64 程序，`work` 是独立的空测试目录。程序拒绝覆盖同名 PPM。

```sh
qemu-aarch64 "$selector" --selftest
for size in 480x640 640x480
do
    for angle in 0 90
    do
        qemu-aarch64 "$selector" --simulate "$size" --initial-model rg28xx \
            --rotation "$angle" --ppm "$work/$size-$angle.ppm"
    done
    sha256sum "$work/$size-0.ppm" "$work/$size-90.ppm"
done
```

| 模拟表面 | 显式传入 0° 和 90° 的实际结果 | 修正后应有结果 |
| --- | --- | --- |
| 480×640 | 两张图都为 `5e5323fe4274c35422547295e9e88e9cc09dacfdd97ddd5c91f43523d1cd4214` | 90° 通过，0° 因逻辑画布宽度不足被拒绝 |
| 640×480 | 两张图都为 `30939cc1cfca3b155ca7ea97be201c633b188633e0f0f2c2e6d263476131910d` | 0° 通过，90° 因逻辑画布宽度不足被拒绝 |

[selector_rescue.c](../tools/boot_selector/twelve_model/selector_rescue.c) 的 `simulation_surface()` 按宽高推断角度。`main()` 解析了命令行角度，模拟分支创建表面时未传下去，真实 `runtime()` 和 `loading_runtime()` 则会接收角度。[现有五组测试](../tools/boot_selector/twelve_model/test_five_panel_menu.py)即便传错角度也可能通过。**已确认模拟测试漏检，真机根因仍未定。**

### 建议按以下顺序定位

| 步骤 | 采集或验证 | 如何决定下一步 |
| --- | --- | --- |
| ① 先补测试 | 模拟分支尊重显式角度，覆盖上表的两个错误组合；用四角不同标记检查方向、边界、16/24/32 bpp、非零偏移和每行填充 | 错误组合不得再生成正常画面。菜单和加载页分别验证。保留原有其他机型自测 |
| ② 分开验证首屏与选机后 | 使用受控诊断候选观察 28XX 原生配置。记录激活机型、route、profile 和最终传给内核的 LCD 配置 | 若原生模式正常，优先增加 28XX 专属试屏入口。可在现有循环尾部增设或独立进入，先检查旧按键表和分组守卫，再决定交互。新增档位时排查测试中固定的 `% 5` |
| ③ 比较加载前后的帧缓冲 | 在早期菜单和加载页分别读 `xres/yres`、虚拟宽高、`line_length`、`bits_per_pixel`、`xoffset/yoffset`。核对最终 `fb0_width/height` 与面板扫描尺寸 | 菜单阶段已折行就先查驱动配置、行跨度、扫描方向和面板初始化。若只在 Android 出错，集中检查下游显示链 |
| ④ 比较系统合成与实体输出 | 核实 `ro.boot.roc_model`、`ro.surface_flinger.primary_display_orientation` 和显示服务报告的物理尺寸、逻辑尺寸、变换。用无个人信息的四角测试图对照系统截图和同帧屏摄 | 截图正常、屏摄异常时优先查 HWC、缓冲区跨度和最终扫描输出。两者都异常时先查合成方向与逻辑画布。检查有无重复旋转，避免全局强制所有机型旋转 |
| ⑤ 验收 | 新卡路径可读、一次启动不污染默认、保存后冷启、重进菜单、休眠唤醒和 Android 游戏全屏。回归其他五组，核对跨组拒绝 | 报告中记录每项结果、次数和候选哈希，只有菜单、加载页及 Android 都可用才关闭 #9 |

主仓库目前没有可直接验证 #9 的附图或现场几何参数。向反馈者优先索取最早异常画面和无隐私的屏摄／截图对照，维护者负责诊断包和底层字段。无需反馈者重复盲按、改环境变量或整卡重写。

## 3　内核、设备树与 USB

### #13 所需的版本对应关系

从两个本地 boot 镜像分别读取 17,686,536 字节的 Image，并提取内嵌 IKCONFIG，对照[仓库保存的 4.9.170 配置](../android/h700-android10/device/roc/rgsp/input/kernel/h700-4.9.170.config)。

| 内容 | SHA-256 |
| --- | --- |
| 0.0.1 Image | `3328c2fab9f19f7ea6a80e34b0a76238cf594bc631f77e05fec32f8adabad042` |
| 0.0.4 Image | `62c4feb1650f1c311e79ebfe75a979bac89f3da77f1ab6e46ad46a8924fdb6e6` |
| 两版解压后的内嵌配置与仓库文件 | `565948300ae2d0f68a8ec85a18be033cde06ad4c46a988bebf708b9ce35cb119` |

逐字节比较两个 Image，差异为 **4,228 个字节**。[面板程序构建脚本](../tools/boot_selector/twelve_model/build_panel_programs.py)中 `BOUNDS['kernel']` 的四个区间依次包含 3、96、4、4,125 个差异字节，区间外为 0。这能限定两份二进制的差异范围，不能由此推出原始编译所用的精确 Git 版本。

- [内核 ABI 工具](../tools/h700_kernel_abi.py)锁定 0.0.1 的 Image。[H616 / Longan 来源记录](H616_ANDROID10_PROVENANCE_20260902.md)中有 H700 的 `device/config/chips/h700/configs/p1/linux/config-4.9` 参考配置。当前[公共入口](PUBLIC_BUILD.md)提取 0.0.1 的已编译内核。
- 建议回复 #13 时明确当前能提供原包校验、配置、模块 ABI 检查和面板适配源码。对应的精确源树版本、厂商差异、工具链、命令及符号版本表需另行核实。能从干净源树重编并复测面板、存储、输入及无线模块后，再提供完整复现说明。
- 性能评估先固定同一台机器、同一版本、同一组模拟器和游戏场景，记录冷启动、帧时间、内存压力与温度。内核变更单独比较，避免把面板或模块差异计入性能收益。

### #5 和 #10 为什么需要区分两份 DTB

| 核对对象 | 0.0.4 结果 |
| --- | --- |
| U-Boot 控制树 | 按 FDT 的 totalsize 截取 139,616 字节，SHA-256 为 `963b015b859a2d1e20b6b27f86e7c92746f4676fb1f46e5248e16a0038528d48`，USB0 `usb_port_type=0` |
| boot 中的 DTB | 137,600 字节，SHA-256 为 `ad6235abef4b9aec43b2f887b6aa0db060cf29130961dcd8f5e30af6b2ebb002`，USB0 `usb_port_type=2` |
| 交给内核的树 | [Test14 的设备模式变更](../tools/release/package_h700_usb_device_test14.py)在控制树上将 2 改为 0。与正式包启动前缀绑定的 24 个正向交接用例最终均为 0 |

回答 [#5](https://github.com/LPF970915/H700Android/issues/5) 时，先确认对方需要 Android 的产品构建目录、[RG35XX H 参考 DTS](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg35xx-h/boot_package/rg35xx-h.dts)，还是具体镜像经选机后的树。后者要记录原始树来源、机型、覆盖值和最终交接结果。只反编译 boot 中的静态 DTB，连 USB 角色都可能判断错误。

**掌机连电脑传文件（#2）。** 正式包 `/system/etc/init/h700-usb-configfs.rc` 和 `/init.usb.configfs.rc` 有 `mtp,adb` 路径。先在已解锁的系统观察文件传输选择、`sys.usb.config` 与 `sys.usb.state`、主机是否枚举 MTP、存储是否出现。分别测试冷插、热插、休眠重连、大文件双向复制和校验。ADB 能授权只证明 ADB 路径有响应，不能据此关闭 MTP 问题。

**掌机连接鼠标或 U 盘（#10）。** vendor 有 USB Host 特性声明，内核启用 Sunxi EHCI0、OHCI0、UDC0、USB HID 与存储，通用 `CONFIG_USB_OTG` 未设置。静态能力与实际 USB0 角色需分开看。先查目标板接口、ID 检测、VBUS 供电与保护，明确可安全返回设备模式。完成硬件核实后依次测 HID、存储枚举、vold 挂载和安全移除。系统 TF1 不应暴露为外置盘，原有 MTP 与授权 ADB 需能恢复。现有证据不足以支持全机型直接切到主机模式。

## 4　从官方 system 和 vendor 核对到的其他事实

| 子系统 | 静态证据 | 候选包验收应回答的问题 |
| --- | --- | --- |
| 发布配置 | `user`，`ro.secure=1`、`ro.adb.secure=1`、`ro.debuggable=0`，系统标签 `dev-keys`。安全补丁声明为 2019-12-05 | 证书来源及更新兼容性是否可追溯？运行时 SELinux 及相关域是否保持 Enforcing？授权 ADB 与非调试应用的权限边界是否保留？ |
| 浏览组件 | `/system/product/app/webview/webview.apk` 的 AndroidManifest 含 `74.0.3729.186` | 在干净系统和升级场景分别核对实际 WebView 提供方，验证网页、登录回跳、视频、手柄焦点、32/64 位应用，以及更新失败后的行为 |
| 俄语 | `ro.product.locale=zh-CN`。解析 framework-res、Settings、SystemUI、PermissionController 和 AT4K 的 APK 资源表均有 `ru` 资源配置 | 系统中是否可离线选俄语？重启后是否保留？掌机设置、桌面、输入法与早期菜单分别覆盖多少？资源存在不保证所有字符串已翻译 |
| 蓝牙 | 有 RTL8821C 配置和固件。vendor VINTF 未列出蓝牙服务，未找到常规 Bluetooth.apk。Bluetooth MIDI 组件不能单独提供标准蓝牙功能 | 目标板 UART、供电、固件下载、服务注册、蓝牙地址和权限能否稳定工作？配对信息能否跨重启保留？ |
| 媒体 | `/vendor/etc/media_codecs.xml` 以 Google 软件组件为主。`/vendor/lib64/` 中的 `libawh265soft.so`、`libawvp9soft.so`、`libawwmv12soft.so` 均为 ELF32 / ARM。`libawh264.so`、`libawh265.so`、`libawvp9Hw.so` 为 ELF64 / AArch64 | 先查 64 位进程实际加载清单和组件注册，再决定移除误引用或补合适 ABI。核对 32 位依赖、Cedar 节点权限、实际解码器名与软解回退，避免只根据文件名判定已启用硬解 |
| HDMI / 充电 | `/vendor/etc/audio_platform_info.xml` 可见 `sndhdmi`。`/vendor/etc/init/hw/init.common.rc` 中的 `vendor.charger` 定义未见 graphics 补充组 | 真机声卡是 `sndhdmi` 还是其他名称？实际充电服务从何处启动、能否访问 fb0、真实电池节点是否匹配？社区 Plus 的 `axp2202-battery/capacity` 只作为线索 |
| 翻盖 | 正式包对应 APK 含 LidProfile、机型及翻盖属性和三款翻盖 ID。交接记录中只有 `rg34xxsp`、`rgsp`、`rg35xxsp` 传入翻盖标识 1。[当前逻辑](../tools/boot_selector/twelve_model/lid/LidProfile.java)还需传感器可读 | 三款翻盖机分别测合盖和唤醒，无盖机检查不出现翻盖通知和后台服务。单独覆盖没有新机型参数的旧兼容路径 |

### 摇杆模块应作为跨分区一致性检查

官方 0.0.4 的 `/vendor/modules/h700_stick_axes.ko` 实测 SHA-256 为 `bb5229fda37b9e8eeee562b4042d7564e294a86cc22ba5108a3ac5ad82da4f23`，与 ramdisk 的 `/grow/h700-optional-axes.sh`、vendor 的 `/vendor/bin/rgsp-stick-axes.sh` 校验值一致。主线[公共清单](../build-support/public/source-manifest.json)中的 0.0.1 参考模块为 `9c8eacf887cd9d00f5416c05b24118ce625e4deef73003f79ea1805c6a31faf5`。

[社区 #4](https://github.com/leisurehuang/H700Android/issues/4#issuecomment-7540999709)的风险出现在将较新启动链与含旧模块的 vendor 组合时。官方现有包已满足这一致性检查，实际轴方向仍须分机型验证。[Test11 的 ADC 修复](ROC_OS_H700_ADC_CONTROL_REPAIR_TEST11_20261117.md)还说明“模块已加载”和“摇杆有有效采样”需要分别验收。

建议把以下条件放到打包结束后的自动检查中。直接从新产物读取启动前缀、内核、控制树、选机程序、显示 rc、两处模块校验值和 vendor 中的真实模块，以对应版本的预期值逐一比较。额外准备一个混入旧模块的负向样本，要求打包检查能明确拒绝，并报告冲突的组件。回退时使用配套的完整组合，避免只换一个分区。

## 5　下一份候选镜像的验收表

下表由[机型目录](../tools/boot_selector/reference_model.py)、[显示配置](../tools/boot_selector/twelve_model/models.py)和[既有机型记录](ROC_OS_H700_TWELVE_MODEL_TEST8_20261116.md)整理。分组采用 0.0.4 的试屏顺序。**这是一份待测清单**，不代表每款已有真机结果。所有机型先测选机、按键、开机与唤醒，再做表内专项。

| 机型 | 组 / 电气档 | 物理 → 逻辑 | 摇杆 | 必查差异 |
| --- | --- | --- | --- | --- |
| RG35XX H | 1 / 1 | 640×480 | 双 | 新卡默认，检查 ADC、两杆独立、L3/R3 和手柄映射 |
| RG35XX Plus | 1 / 4 | 640×480 | 无 | 无盖无杆，优先验证 Wi-Fi、蓝牙、硬解、HDMI、关机充电 |
| RG35XX 2025 | 1 / 4 | 640×480 | 无 | 现借用 Plus 配置，单独验证面板。按无 Wi-Fi 配置检查离线首启 |
| RG28XX | 1 / 5 | 480×640 → 640×480 | 无 | #9 三段画面、专用试屏入口、离线首启 |
| RG35XX Pro | 1 / 9 | 640×480 | 双 | 同分辨率独立时序、两杆方向和中心 |
| RG35XX SP | 1 / 8 | 640×480 | 无 | 独立时序，验证合盖、休眠、唤醒后按键 |
| RG40XX V | 2 / 7 | 640×480 | 单 | 第二组默认，单杆可用且没有虚构第二杆 |
| RG40XX H | 2 / 6 | 640×480 | 双 | 从 V 切 H 并保存，独立验证真实游戏中的双杆输入 |
| RG34XX SP | 3 / 0 | 720×480 | 双 | 翻盖及双杆同时生效，重启和唤醒后不丢轴 |
| RGSP | 3 / 0 | 720×480 | 无 | 与 34XX SP 的机型、翻盖和无杆策略分别核对 |
| RG34XX 直板 | 4 / 2 | 720×480 | 无 | 使用直板电气档，确认不拉起翻盖服务 |
| RGCubeXX | 5 / 3 | 720×720 | 双 | 方屏布局、缩放、输入法边界及双杆映射 |

### 共用验收流程

1. **先固定样本。** 记录公开版本号、压缩包 SHA-256、源码提交、构建类型、签名身份摘要与回退版本。设备身份在本地确认型号、传输方式和序列号，公开记录仅保留机型和硬件差异。每次只连接目标会话，按键后先观察结果，不做盲重试。
2. **启动和操控。** 在事先准备的候选环境核对未保存、一次启动、保存默认、冷启动、重新选机。逐项检查方向、A 确认、B 返回、L2/R2、锁屏、拼音、应用切换与休眠恢复。对有杆机型同时检查原始输入、系统手柄检测及至少一款实际游戏。
3. **首启与联网。** 覆盖第一次进入 AT4K、已有其他 HOME、输入法尚未就绪、已有联网探测设置及断网启动。无线机型分开测 2.4 GHz、5 GHz、WPA2、WPA2/SAE 混合、纯 SAE、旧保存项、冷启动和热重启。分别记录 SDIO 枚举、开关、关联、获取地址、访问与系统联网判定。纯 SAE 不应悄悄降级为开放网络。
4. **系统完整性。** 在正式权限配置下检查受信任 ADB、MTP 双向传输、TF1 与外部存储边界。设备模式不得因实验性 OTG 功能丢失。若验证升级，独立检查错误签名、目标不匹配、包损坏、空间不足、断电恢复和保留数据，升级入口不得自动转入整卡写入。
5. **归档可复核结果。** 每一项记为通过、失败、未测或不适用，附通过次数 / 尝试次数、最早失败步骤及脱敏证据。建议关键路径至少做 3 次独立冷启动、3 次热重启、5 次休眠唤醒作为首轮筛查，间歇性问题增加样本，公布分母。次数是建议值，未实测机型保持未测。

| 候选哈希 / 机型 | 路径与条件 | 结果与次数 | 最早失败点 / 脱敏证据 | 对照版本 / 下一步 |
| --- | --- | --- | --- | --- |
| 待填 | 待填 | 未测 | 待填 | 待填 |
