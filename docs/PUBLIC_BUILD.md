# 在自己的电脑构建 H700 Android 镜像

本入口用于从 H616 Android 10 基础源码编译 ROC OS 的 **ARM64 user Android 用户空间**，随后生成包含启动区、system、vendor 和空 userdata 的完整 `.img.gz`。H700 bootloader、kernel、DTB 和 ramdisk 基础运行环境沿用 0.0.1，不声称从源码重编所有启动组件。

当前入口不依赖作者的 `/home/lpf` 路径、历史 `out` 收据或生产签名备份。构建者使用自己的五组密钥，生成的镜像不会与官方签名镜像具有相同 SHA256，也不能直接覆盖安装官方平台签名的应用。

公共输入闭合检查和工具验证记录见 [PUBLIC_BUILD_STATUS.md](PUBLIC_BUILD_STATUS.md)。独立环境完整编译、烧录和实机验收是不同阶段；有构建脚本不等于已完成这些验收。全 H700 面板兼容仍未完成。

## 资料完整性与剩余工作（2026-11-13）

这是 11 月 13 日的历史盘点。下方步骤需要包含对应清单、覆盖层和工具的同一版源码，还需要 H616 分享中的 `android.tar.gz`、H700 分享中的指定 0.0.1 镜像、Linux 构建环境和自己的签名身份。请先按第 3 节确认检出版本。12 月 29 日的源码检查点补齐了旧提交 `389f2bc` 缺少的输入。RC1 镜像未发布，社区构建不依赖该镜像。

已经通过的是输入准备、工具测试和使用已有参考 system/vendor 的整卡组装读回。下一步验收是：

1. 在干净环境仅使用公开资料，完整编译 Android 分区并完成整卡打包。
2. 对这份自编镜像进行实机首启和功能验收，记录实际机型与面板；已有其他版本的实测结论保持原范围。

当前流程沿用 0.0.1 的 kernel、DTB、bootloader 和基础 ramdisk。若要求这些启动组件也全部从源码重编，仍需对应版本的源码锁定、配置与完整构建步骤。此项超出当前用户空间重编入口的范围；官方私钥不需要上传，构建者按下文生成自己的签名。

## 0.0.2 覆盖层更新（2026-11-14）

11 月 14 日公开源码加入 Navigation17、时间默认资源覆盖及 0.0.2 版本标识，当时清单含 1,757 个目标。该版输入核对范围见 [validation-20261114.json](../build-support/public/validation-20261114.json)。

11 月 15 日进一步加入 Navigation18 和 ViewRoot 导航恢复保护，当前清单有 1,759 个目标、626 个仓库输入。当前公共导航回归、输入闭合和 11 项公共工具测试通过，见 [validation-20261115.json](../build-support/public/validation-20261115.json)。真实增量生产构建已完成 framework、双 ABI ART 和完整依赖 preopt，并合入共用 Test6；整卡封装、独立镜像验收及 Windows 哈希核对通过，实机尚未验收。详见 [导航恢复修复](ROC_OS_NAVIGATION_RESUME_FIX_20261115.md)及 [Test6 说明](ROC_OS_H700_MANUAL_SELECTOR_TEST6_20261115.md)。外部启动资产继续固定为指定 0.0.1 输入；独立环境完整重编与该自编镜像的实机验收仍待完成。

## 当前主线与历史发行包

2026-12-29 更新。启动清单已升级到第二版。更新前生成的提取、准备和编译收据缺少启动清单与外部输入清单的摘要。请保留旧目录，另选新的工作目录、解压树和输出路径，按本页第 3 节起重新操作。已有签名身份可以继续使用。检查本地 RC1、离线恢复源码和区分不同构建所需材料，见[第一阶段手册](H700_STAGE1_RECOVERY_20261229.md)。

主线自编版本显示 `0.0.4-community`。Ubuntu 构建时请使用本次检出的清单和覆盖层，避免混用不同版本的文件。当前清单已加入 USB 功能切换和按机型设置屏幕方向的规则，启动资产仍取自固定 0.0.1。RG28XX 独立试屏需要额外的启动链调整。各项验证范围见[构建状态](PUBLIC_BUILD_STATUS.md)。

## 0.0.4 覆盖层（2026-11-22）

发布时的公开清单包含 1,766 个目标和 633 个仓库输入。本版新增输入法、手柄映射和检测工具。官方五组面板与最终整卡封装的入口见[源码地图](TEST10_SOURCE_MAP.md)。社区镜像继续使用指定的 0.0.1 启动资产。[正式版校验](ROC_OS_0.0.4_20261122.md)

2026 年 11 月 30 日，主分支加入 WPA2 混合网络兼容，以及首启桌面、导航和探测默认值调整。当前清单和验证范围见[公共构建状态](PUBLIC_BUILD_STATUS.md)。

## 1. 下载外部大文件

| 输入 | 获取方式 | 用途 |
| --- | --- | --- |
| `android.tar.gz` | [H700_Android_Example](https://pan.baidu.com/s/1carfBOv4uB0bM9LoRLqmrw?pwd=H616)，提取码 `H616` | 完整 Android 基础树、厂商 HAL 与工具链 |
| `ROC_OS_ARM64_ver0.0.1.img.gz` | [H700_Android](https://pan.baidu.com/s/12mIL9R38oy65ldhGujHWuw?pwd=H700)，提取码 `H700` | 提取确定版本的 H700 启动资产和必要二进制输入 |
| `longan.tar.gz` | 上述 H616 分享 | 内核/BSP 参考；本用户空间构建入口不编内核，无须先构建 Longan |

源码包位置：`H700_Android_Example/Orange Pi Zero 2（H616）/H616_Android_Source_Code/`。大小、哈希和镜像分区范围固定在 [external-inputs.json](../build-support/public/external-inputs.json)，既有来源见 [H616 来源记录](H616_ANDROID10_PROVENANCE_20260902.md)。不要使用名称相似的其他版本代替。

0.0.1 gzip 为 **591,043,813 字节**，SHA256：

```text
e72580e8c4e4afc8b08b50570ad6beebf46a435ee6e8b32b7a943f21786a6346
```

镜像和大型上游源码留在网盘，Git 只保存必要修改、复制配方、工具和校验清单。

## 2. 准备 Linux 环境

使用 x86_64 Linux；作者保留环境为 Ubuntu 24.04 / WSL2。WSL 应启用 systemd，源码和输出放在 Linux ext4 文件系统，避免 NTFS 大小写、权限和符号链接差异。以下命令在 Linux bash 中执行，示例路径均可替换，工具处理的路径不要包含空格。

基础软件：

```sh
sudo apt update
sudo apt install build-essential gcc-multilib g++-multilib bc bison flex gperf libtool \
  git curl rsync zip unzip xz-utils lzop m4 patch \
  libssl-dev libxml2-utils zlib1g-dev lib32z1-dev libncurses-dev \
  python3 openssl e2fsprogs util-linux sudo systemd qemu-user
```

Python 需 3.11+。Android JDK、交叉编译器和旧 Python 工具优先使用基础源码包自带版本；不要求把 Android 10 改成当前系统 JDK。RenderScript 旧主机 Clang 需要真正的 `libncurses.so.5` / `libtinfo.so.5`，脚本会从已校验的 GCC sysroot 复制到独立兼容目录，不将 ABI6 软链冒充 ABI5。

基础树里的 `build/envsetup.sh` 可以相对链接到 `make/envsetup.sh`，上述两份 GCC 库可以在指定目录内分别链接到 `libncurses.so.5.9`、`libtinfo.so.5.9`。准备工具仅对[这三个指定输入](../tools/public_build/common.py)识别原始链接，拒绝改向、嵌套链接和越界。也可使用相同内容的普通文件。库文件按清单校验，环境脚本的实际内容会在准备时记录并在构建检查时复核。

源码树已有记录约 48.4GB 普通文件载荷，此外还需保存下载包、编译输出和整卡打包文件。每个整卡 raw 逻辑长度约 32.43GB；应使用支持稀疏文件的文件系统，不能用旧脚本的空闲空间阈值推断完整构建只需要 40GB。

## 3. 克隆与解压

使用 Git 时，克隆主分支后先核对必需源码与当前提交。检查通过会显示 `COMMITTED_INPUTS_OK`。使用维护者保留的本地快照时，先按[恢复手册](H700_STAGE1_RECOVERY_20261229.md)解包到新目录，进入该目录后执行 `python3 -IBS tools/recovery/check_sources.py`，通过后从 `REPO=$(pwd)` 继续。两种方式都应在下载和解压前解决缺项。

```sh
git clone --branch main https://github.com/LPF970915/H700Android.git || exit 1
cd H700Android || exit 1
python3 -IBS tools/recovery/check_sources.py --require-committed || exit 1
REPO=$(pwd)
WORK="$HOME/roc-community-work"
mkdir -p "$WORK"

# 替换为实际下载位置。先核对 external-inputs.json 中的大小和哈希。
ANDROID_ARCHIVE=/path/to/android.tar.gz
REFERENCE_IMAGE=/path/to/ROC_OS_ARM64_ver0.0.1.img.gz
sudo -v
bash "$REPO/tools/public_build/run-limited.sh" \
  python3 "$REPO/tools/public_build/verify_downloads.py" \
  --android "$ANDROID_ARCHIVE" --image "$REFERENCE_IMAGE"
tar --no-same-owner -xzf "$ANDROID_ARCHIVE" -C "$WORK"

SOURCE="$WORK/android"
INPUTS="$WORK/image-inputs"
BUILD_OUT="$WORK/android-out"
KEYS="$HOME/.roc-community-keys/v1"
```

不要把这一流程应用到仍在使用的作者工作树，也不要按日期重放历史 `prepare_*` 脚本。`tools/public_build/` 是本指南的独立入口。

## 4. 提取必要输入，生成自己的签名

```sh
# 有 sudo 的普通构建用户先在交互终端刷新授权，包装器不会等待输入密码。
sudo -v
bash "$REPO/tools/public_build/run-limited.sh" \
  python3 "$REPO/tools/public_build/extract.py" \
  --image "$REFERENCE_IMAGE" --output "$INPUTS"

# 仅首次生成。已有身份应继续使用，不要每次编译重新生成。
python3 "$REPO/tools/public_build/keys.py" --output "$KEYS"
```

提取器校验完整 gzip/raw 身份及分区哈希，从普通镜像文件提取必要驱动、固件、壁纸和 AT4K。它不访问物理磁盘，不提取 userdata。原镜像中的工作站 ADB 授权不会带到新镜像。

[启动清单](../build-support/public/boot-sources.json)中的 `archive_sha256` 用于检查 0.0.1 ramdisk 内的原件。只有 `grow/grow-userdata.sh` 另列 `replacement_sha256`，用于核对仓库的新版脚本和打包后读回的脚本。另三项脚本保留原字节。旧哈希和新哈希都有明确用途，不能互换。

如要独立复核这条路径，可在 Linux 上运行[可选集成测试](../tools/public_build/test_reference_image.py)。测试在临时目录内完成真实提取、引导前缀替换和回读。指定原始 BSP 后还会复制必要文件，在副本上检查全部覆盖目标。测试使用临时签名身份和参考包中的三个辅助程序，不读取正式密钥，不编译 Android。需要足够的临时磁盘空间，运行这项测试无需提前生成正式构建输入。

```sh
sudo -v
bash "$REPO/tools/public_build/run-limited.sh" env \
  H700_TEST_REFERENCE_IMAGE="$REFERENCE_IMAGE" H700_TEST_BSP_ROOT="$SOURCE" \
  python3 -IB "$REPO/tools/public_build/test_reference_image.py" -v
```

五组签名为 `releasekey / platform / shared / media / networkstack`，每组有 `.pk8` 和 `.x509.pem`。私钥保留在仓库和源码树外，妥善备份。此流程不需要、也不分发项目官方私钥。

## 5. 应用最终修改层

```sh
# 默认只校验和列出计划。
python3 "$REPO/tools/public_build/prepare.py" \
  --source "$SOURCE" --inputs "$INPUTS" --keys "$KEYS"

python3 "$REPO/tools/public_build/prepare.py" \
  --source "$SOURCE" --inputs "$INPUTS" --keys "$KEYS" --apply
```

[source-manifest.json](../build-support/public/source-manifest.json) 固定输出路径、权限与 SHA256。每个文件来自 Git 覆盖层、基础源码树中的已有文件，或已校验镜像输入。未修改的 Services/Vold/Resize 等源码由复制清单复用，不重复上传完整树。

替换的原文件保存在新源码树 `.roc-public/before/`；签名只创建指向外部目录的链接。准备成功后保留该树和输出用于增量构建，不再次运行首次准备步骤。

提取、准备、构建和打包收据依次绑定 `source-manifest.json`、`boot-sources.json` 和 `external-inputs.json` 三份清单。任一清单变化后，都要重新提取，另行解压并准备一棵源码树，使用单独输出目录。构建入口和成功收据生成器逐项复核已准备目标的 SHA256、大小和权限。校验范围限于列出的目标文件和指定输入。

可先单独检查 Git 内输入和复制配方：

```sh
python3 "$REPO/tools/public_build/validate_manifest.py"
python3 -B -m unittest discover -s "$REPO/tools/public_build"
python3 -IBS "$REPO/tools/recovery/check_sources.py"

# 可选。在未改动的 Linux BSP 上复核复制来源和基础摘要，不需要密钥。
python3 -IBS "$REPO/tools/recovery/check_sources.py" --bsp "$SOURCE"
```

该检查不读取完整基础源码和参考镜像载荷，不能代替后续准备、编译和实机验证。0.0.4 版本、Navigation18、ViewRoot 导航保护和时间默认配置来自当前源码覆盖层；外部启动资产继续固定为 0.0.1 输入，避免让新输出成为自身构建前提。

## 6. 编译 Android 分区

当前清单使用自签的 LeanbackIME。构建模块 `ROCLeanbackChecksum` 在安装 `LeanbackIME.apk` 后生成 `system/etc/rgsp/leanback.sha256`。构建记录绑定 APK 的 SHA-256，打包还会从实际 `system.img` 读回两者并比对。旧清单的构建记录不能直接复用。若同一秒内替换文件导致旧版 Ninja 漏掉时间戳变化，检查会拒绝打包。请确认使用同一套源码与签名，并用单独的新输出目录重建。不要把官方校验值手工复制到自签系统里。

```sh
sudo -v
bash "$REPO/tools/public_build/run-limited.sh" \
  bash "$REPO/tools/public_build/build.sh" "$SOURCE" "$BUILD_OUT"
```

入口执行 `lunch roc_os_release_candidate-user` 与 `m -j1 systemimage vendorimage ramdisk`。资源限制为一个 CPU 的合计配额、CPU0–1 亲和性、6GiB RAM、512MiB swap、nice19、idle I/O 和单批三小时上限，并与项目已有构建共用互斥锁。宿主至少需要两个可用逻辑 CPU 以符合该亲和性设置。

成功产物在：

```text
$BUILD_OUT/target/product/roc_os_source64/system.img
$BUILD_OUT/target/product/roc_os_source64/vendor.img
$BUILD_OUT/target/product/roc_os_source64/ramdisk.img
```

超时后先查看实际退出与日志；确认没有构建进程仍在运行，再在相同树、输出和签名身份上续编。失败不可视为成功，也不要清除唯一源码或切换签名来掩盖错误。

## 7. 生成可烧录整卡镜像

```sh
sudo -v
bash "$REPO/tools/public_build/run-limited.sh" \
  python3 "$REPO/tools/public_build/pack.py" \
  --inputs "$INPUTS" \
  --product "$BUILD_OUT/target/product/roc_os_source64" \
  --output "$WORK/community-card-v1"
```

打包器展开新编译的 system/vendor，检查文件系统与 user/认证 ADB 属性，从新 system 更新三项静态扩容工具，保留已知 H700 kernel/DTB，重新创建空 userdata，再组装 GPT 整卡文件。分区写入读回和完整 gzip 解压哈希通过后才写入 `result.json`。

打包前再次核对成功构建收据绑定的三份清单与三个分区哈希。最终 `result.json` 保留三份清单、构建收据、原始扩容脚本和最终扩容脚本各自的 SHA256。

输出为 `ROC_OS_ARM64_community.img.gz`，**不是官方签名 0.0.1 的逐字节复刻**。它不会导入已有个人数据或预授权 ADB 主机；首次 ADB 连接需在设备界面授权。打包器只写新目录中的普通文件，不自动烧录。

构建收据和打包器分别核对摇杆模块。公共流程使用 0.0.1 的早期开机脚本，须配合该版的 RG34XX SP 模块。0.0.4 的十二款机型脚本与模块属于另一套组合，单独替换其中一个会被拒绝。旧收据缺少校验字段时需重新生成构建收据，不要手填哈希。

可单独核对本地普通文件，支持标准布局的 `.img` 或 `.img.gz`。需要 Linux 上的 `debugfs` 和可写的临时目录。检查仅读到 vendor 分区末尾，核对调用行、脚本、模块和旧服务禁用状态。它不执行镜像中的程序，也不验证完整下载或物理摇杆。

```sh
python3 "$REPO/tools/public_build/check_axes.py" "$WORK/community-card-v1/ROC_OS_ARM64_community.img.gz"
```

自编成功不证明其他 H700 型号的显示、电源或 USB 已兼容。实际烧录应按适用机型使用独立测试 TF1 并核对目标卡；现有 Wi-Fi、合盖唤醒、USB 恢复、焦点问题和面板边界不会因重新签名自动解决。
