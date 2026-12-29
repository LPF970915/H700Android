# H700 Android 第一阶段修复与恢复手册

2026-12-29 · [项目复核](H700_PROJECT_REVIEW_20261229.md) · [RC1 发行说明](ROC_OS_0.0.5-rc1_20261228.md) · [社区构建](PUBLIC_BUILD.md) · [十二机型实测表](H700_RC1_MATRIX_20261229.csv)

**主分支包含第一阶段源码、工具和验证摘要。** 新检出后按[社区构建第 3 节](PUBLIC_BUILD.md#3-克隆与解压)验证提交即可。Git 不包含 RC1 镜像、下文的维护者备份、四份本地面板夹具、WSL 环境或签名材料。普通源码检查无需这些文件。

RG35XX SP 的本地实测继续使用原来的 0.0.5 RC1。第一阶段没有合成替代包、刷卡、修改设备或更新历史验证记录。若已经完成首次启动，首启项暂留待测，不用重置设备。

| 任务 | 需要保全的材料 | 可以验证的范围 |
| --- | --- | --- |
| 继续实测 | 原始 `ROC_OS_ARM64_ver0.0.5-rc1.img.gz` 和独立记录的摘要 | 压缩包身份，实机结果另外记录 |
| 离线恢复工程 | 第一阶段源码包、独立恢复脚本及从可信记录另存的两份 SHA-256 | 改动和未跟踪源码、覆盖层、工具、配套文档及四份面板夹具。包内没有 Git 历史 |
| 复核现有 RC1 | 恢复工程、0.0.4 与 RC1 原包、本机 Linux 工具和依赖 | 复核现有成品。初次合成 RC1 另需 combo2 和其收据 |
| 重建更早的增量产物 | 原有 Linux BSP、预编译工具、对应的构建中间件和签名身份，另按各构建入口的输入清单核对 | 仅部分输入有现成的独立哈希，不能仅凭源码包删除 WSL |
| 社区构建 | 同版工程、指定 H616 Android 源码包、0.0.1 参考包、Linux 环境与构建者自己的五组密钥 | `0.0.4-community` 用户空间和 0.0.1 启动资产。独立全编译和实机验收仍待进行 |

## 1. 先核对现有材料

在工程根目录用 PowerShell 和 Python 3.12 执行。只恢复了源码时用第一条。Git 检出另用第二条核对当前提交。后两条仅供持有对应面板夹具和镜像的维护者选用。镜像检查逐个流式读取压缩文件，缺文件会失败，不会自动下载。

```powershell
py -3.12 -I -B -S tools/recovery/check_sources.py
py -3.12 -I -B -S tools/recovery/check_sources.py --require-committed
py -3.12 -I -B -S tools/recovery/check_sources.py --git --panels
py -3.12 -I -B -S tools/recovery/check_sources.py --installed-images --reference out/roc-os-h700-usb-mtp-default-verified-20261108/ROC_OS_ARM64_ver0.0.1.img.gz
```

以如下文件为准。移到其他位置可单独传入 `--rc1`、`--combo2`、`--release004`、`--reference` 和对应路径。`--installed-images` 还检查作者工具能找到前三个输入。核对的是 gzip 大小与 SHA-256。原始整卡内容和分区摘要另见[历史 RC1 记录](../build-support/validation/roc-os-0.0.5-rc1-20261228.json)。

| 文件相对路径 | 字节 | SHA-256 |
| --- | ---: | --- |
| `out/roc-feedback-20261228T051234Z-rj4u1bj0/ROC_OS_ARM64_ver0.0.5-rc1.img.gz` | 830,111,243 | `a47ebb837cc8da5aa0c04367110db9b90629682f1a0e830103a6e77da3b3b9bb` |
| `out/roc-feedback-20261227T194610Z-un0_1noy/ROC_OS_ARM64_ver0.0.4-feedback-test1-combo2.img.gz` | 830,111,272 | `92de718e1b7d22fea887c1392f1733b21ed76d9ac40d12d5a59d999f9b060b38` |
| `out/roc-os-0.0.4-20261122/ROC_OS_ARM64_ver0.0.4.img.gz` | 735,536,681 | `4a4e9fd4e980b7d9effd3d23f4d423bedd8a615705de3175d6bb333b4df0e53e` |
| `out/roc-os-h700-usb-mtp-default-verified-20261108/ROC_OS_ARM64_ver0.0.1.img.gz` | 591,043,813 | `e72580e8c4e4afc8b08b50570ad6beebf46a435ee6e8b32b7a943f21786a6346` |

两个上游归档的路径、大小、SHA-256 和 MD5 见[外部输入清单](../build-support/public/external-inputs.json)。已逐字节流式核对本地 `android.tar.gz` 和 `longan.tar.gz`。后者仅用于内核和 BSP 参考。换盘后可用 `check_sources.py --android <文件> --longan <文件>` 复核大小和 SHA-256，过程要读取约 23.7 GB。没有解压第二份完整 Android 树。

## 2. 丢失工作区时如何恢复

本机恢复材料放在被 Git 忽略的 `.h700-recovery/`。这里的两份 ZIP 都保留。它们占用同一台主机的空间，只能处理误删或修改，不能覆盖整盘损坏。应单独离线保全下表、`restore_source.py`、两份摘要以及上节的外部材料。私钥沿用已有私密保全方式，不加入源码 ZIP、Git 或公开报告。

| 文件 | 用途 |
| --- | --- |
| `stage1-20261229.zip` 和 `.zip.sha256` | 首选。修复后的本地检查点，含下文四份夹具。最终 SHA-256 另见交付记录，避免在包内手册循环引用整包哈希 |
| `pre-stage1-20261229.zip` 和 `.zip.sha256` | 回看修复前现场，含原来未提交的修改和 3 个旧验证脚本。1,255 个文件，SHA-256 为 `fef73d62dfef17b231ece7fd1787704e82aaecaca617833d4b2966b4fccf32ec`。这份保留了旧故障 |
| `restore_source.py` | 独立恢复程序，Python 3.10+ 标准库即可。SHA-256 为 `32fe8f8bba585c36284e7f63397fca3464170c22ec8c2c5f6525984e11791c13` |

在恢复材料所在目录执行。先把下面的占位符换成从独立可信记录核对过的 SHA-256。父目录应已存在，目标目录必须不存在。不要直接覆盖现有工作区。相邻的摘要文件可用于排查传输损坏，不能单独证明来源。

```powershell
$zip = 'stage1-20261229.zip'
$expected = '<另存的 64 位小写 SHA-256>'
$dst = 'D:\Works\H700Stage1Clean'
$scriptHash = (Get-FileHash -LiteralPath .\restore_source.py -Algorithm SHA256).Hash.ToLowerInvariant()
if ($scriptHash -cne '32fe8f8bba585c36284e7f63397fca3464170c22ec8c2c5f6525984e11791c13') { throw 'Restore tool mismatch' }
py -3.12 -I -B -S .\restore_source.py $zip --sha256 $expected --verify
if ($LASTEXITCODE -ne 0) { throw 'Archive check failed' }
py -3.12 -I -B -S .\restore_source.py $zip --sha256 $expected --restore $dst
if ($LASTEXITCODE -ne 0) { throw 'Choose a fresh path and check the failure' }
py -3.12 -I -B -S "$dst\tools\recovery\check_sources.py" --panels
```

- 先校验整包，再检查成员列表、路径、类型和各文件 SHA-256。遇到重名、越界、链接、大小异常或已有目标即停止。写入后逐项回读。恢复过程不从包内导入代码。中途失败保留现场，解决原因后选择全新目录。
- 需要历史对照时，用上表旧压缩包、旧摘要和不同的新目录，只运行到 `--restore`。旧版没有 `check_sources.py`。不要把旧归档合并回新工作区。
- Linux 可用 `python3 -IBS restore_source.py` 加相同参数，恢复到 ext4 上的新目录。还原程序会设置 POSIX 文件权限。单用解压软件可能改变换行、权限或遗漏隐藏文件。
- 恢复出的工程没有 `.git`。基线提交为 `389f2bc0743ee1c98501c78654bd997a355ba593`。若需要历史，另取该提交到新工作树，对照恢复副本审阅差异。仅回到这个提交会丢失当时尚未提交的 33 项 RC1 输入变化。保留原工作树、现有签名及外部材料，直到新环境核验通过。
- 如只移动了外部材料，先检查 SHA-256。按上节原相对路径恢复原包，或用带路径的单项检查先行验证。只保留最终 RC1 可以继续实测，但无法替代合成所需的 combo2。

## 3. 本次补齐的依赖

[一级清单](../build-support/recovery/rc1-stage1.json)固定两份索引和 385 个额外文件。检查器展开原始 RC1 的 39 项、v5i 的 364 份冻结源码和社区清单的 632 个不同仓库输入。三者按路径去重后是 741 个，加上两份索引与补充文件，共 1,128 个。单独打包的手册等配套文件在 ZIP 里逐项记录摘要，不计入这 1,128 个。清单本身由可信 ZIP 或独立保存的清单摘要保护。

- [原始输入盘点](H700_RC1_INPUT_AUDIT_20261229.csv)记录的是修复前的 96 个文件。现有 39 项对应**独立复验**记录。初次合包仅 38 项与其相同，差异为主机测试 `replay_gpt.py`。更早的 combo2 记录也是历史证据，不能要求现有工具与每一阶段都相同。
- 入口 `feedback_rc1.py` 顶层导入依赖、本地工具和附加脚本已纳入检查。三个曾从 `out` 动态加载的脚本已提取所需定义到[引导验证夹具](../tools/boot_selector/twelve_model/handoff_fixture.py)。[加载器](../tools/boot_selector/twelve_model/verify_final_handoff.py)先检查固定路径和完整 SHA-256，再加载同一份字节，不会从旧输出目录导入程序。三个原件只供回溯。
- [根目录](../.gitattributes)和[公共构建目录](../build-support/public/.gitattributes)的 Git 属性保留了 6 份历史输入和 11 份旧验收文档原有的 CRLF 或混合换行，固定主机保护脚本和属性文件的 LF。另有 6 份辅助文件允许两个明确的检出摘要，详见 `checkout_sha256`。这些例外不包含 RC1 原始 39 项、冻结源码文件或社区覆盖层输入。
- `--git` 报告本机与 HEAD 的差异。发布前在审核过的干净提交上运行 `--require-committed`，存在缺失、未跟踪或修改的必需文件时应失败。即便 Git 报告没有差异，严格检查仍会按当前 Git 换行规则重新计算文件对象标识，逐一与提交中的内容和可执行位比对。它只检查必需源码、索引和一级清单。检查范围共 1,129 个文件，包含一级清单本身。维护者备份创建于提交前，保留当时的手册和测试记录。
- 如需在本版另存副本，指定独立新文件名，例如 `py -3.12 -I -B -S tools/recovery/check_sources.py --panels --snapshot .h700-recovery/another-copy.zip`。该命令只收白名单，不扫描整个 `out`，不覆盖已有包。省略 `--panels` 的副本只有仓库内容。后续有意变更源码时应单独评审变更和版本，另建检查点，不能为消除报错直接改写历史哈希。

### 新包中的四份面板夹具

这些是本地实测前离线验证的输入。不可用其他批次的同名文件替代。`--panels` 要求四项齐全。没有给社区构建增加这些依赖。

| 路径 | SHA-256 |
| --- | --- |
| `out/roc-os-h700-universal-rg35xxh-20261107/toc/16793600-u-boot.bin` | `a11271e1276173cee48bd5705d068fd8446cfc0ffb43fca70b3b6808c2e9d0db` |
| `out/rg34xx-boot-analysis-20261114/twelve-uboot-streams-20261116-v1/tables.json` | `be67cd4f51b6216f22645ab636b38c1f97a02e01a0d1aaca011dd0c538c368d3` |
| `out/twelve-model-panel-programs-20261117-v7/uboot.panel.elf` | `747fd9a2d66d34c78e1b212ad3b04ca464d375b05b8832624f018229ccfa28e6` |
| `out/twelve-model-panel-programs-20261117-v7/kernel.panel.elf` | `93f07fa1aa3c31ad31181c64f788d97accd0d8da8a4a9f27fd85c0453c0e0822` |

### 仅旧快照还原的脚本

| 路径 | SHA-256 |
| --- | --- |
| `out/test6-fastboot-readonly-20261116/independent-final-handoff-v4/audit.py` | `c40df9d456efad535c23b8df4ae63fb82acf5e0a307fb4085b6f0261d7853d5e` |
| `out/boot-selector-integration-20261114/actual-uboot-parser-v1/probe.py` | `872801837929835d0f02fda19bb4f055596024d5ee2f6691f0992c75cd10d747` |
| `out/boot-selector-integration-20261114/actual-uboot-parser-v1/real_fdt_probe.py` | `c0e6b4f47f7ef80bc72eb393c0d52b4cba15e637703bb6726c3af750290639ac` |

## 4. 在 Linux 中核对工程外的依赖

执行前先在 Linux 进入工程根目录。下面两项只做检查，不编译、不签名、不运行模拟器。第一条使用未准备的 Android BSP。第二条针对作者保留环境，用指定解释器运行，不加 `-S` 或 `-O`。

```sh
python3 -IBS tools/recovery/check_sources.py --bsp /home/lpf/h700-android10/android
/home/lpf/roc-h700-panel-tables-20261114-v2/venv/bin/python -IB tools/recovery/check_linux_inputs.py --incremental
```

| 检查 | 依赖与恢复办法 |
| --- | --- |
| 社区基础树 | [指定源码包](PUBLIC_BUILD.md)在新的 Linux ext4 目录重新解压。检查 8 项基础文件和 1,120 个不同的实际复制来源。不要把已覆盖源码树中的目标字节当作原件 |
| 本机运行时 | 保全 x86-64 Linux、原路径虚拟环境、Unicorn 2.1.4、Python 3.11+、make、qemu-aarch64、e2fsprogs 及对应的 Linux 工具。若重建虚拟环境，先在隔离位置检查版本和模块，再恢复原路径 |
| RC1 工具 | [检查器](../tools/recovery/check_linux_inputs.py)复核四份夹具、实际 Python 导入、39 项运行输入、9 个工具文件和原 BSP 的 Provision 源码。工具哈希取自源码内已有记录 |
| 增量依赖 | `--incremental` 扩展到 [feedback_android.py](../tools/release/feedback_android.py) 的 20 项，已包含前面的 9 项。保留 `/home/lpf/h700-android10/android` 和 `/home/lpf/roc-os-user-20261104/out` 及实际依赖的构建中间件。仅凭这 20 项无法恢复所有产物，缺失时须找回对应环境或在新目录重新构建、另行验收 |
| 签名 | 社区正式构建需构建者自有的 `releasekey`、`platform`、`shared`、`media`、`networkstack` 五对证书和私钥。更新时沿用同一身份。若丢失，先恢复原有离线副本，重新生成的密钥不能替代旧身份。此次未读取正式私钥 |
| 历史资产 | 保护本地保全目录和仍存在的历史输入。v5i 镜像早于 USB 和网络修复，部分旧镜像和分区材料已不在原位置，不能依靠冻结源码恢复原字节。参见[空间复核](STORAGE_REVIEW_20261229.md) |

如以后需要正式合成，请先核对[主机保护](FEEDBACK_BUILD_GUARD_20261228.md)和[RC1 复验步骤](ROC_OS_0.0.5-rc1_20261228.md)。本机继续走 `tools/build_h700_low_pressure.ps1 -Execute`，先检查限额，所有构建和验证串行运行。不要在未核对工作区路径、外部依赖和资源限额时直接执行历史构建脚本。主机没有可用的主板实时电压读数，不能据 CPU 采样推断供电稳定。

## 5. 社区构建哈希冲突与重试

[启动清单](../build-support/public/boot-sources.json)将参考包和最终输出分开。旧版用一个摘要检查两个版本的扩容脚本，遇到正确的新脚本也会失败。现在提取前检查仓库中的成品来源，提取时检查原件，写入后再从最终启动前缀读回引导归档，核对内容、权限、属主与唯一性。

| `grow/grow-userdata.sh` 所处阶段 | 期望的 SHA-256 |
| --- | --- |
| 固定 0.0.1 归档原件 | `24b0a5cb0cf2322eeaed34add37eecd7f349f93e6ff1bac3a7e17f654c55dd9f` |
| 仓库替换件、输出归档 | `f12208672bfe87ba141bcc4f4666e97719a4ad730f167840dcb17fdfd9a329d1` |

另外三个脚本仍使用原件摘要。准备、编译记录和打包都要确认提取收据对应本次的三份清单。遇到旧收据请保留现场，按[社区指南第 3 节](PUBLIC_BUILD.md#3-克隆与解压)另建工作目录重新提取、准备和构建，保留已有密钥。不要把旧摘要改写成新摘要，也不要混用不同批次的输出。

## 6. 本轮实际验证

下表记录提交前从源码快照恢复的独立工作区。包内一级清单 SHA-256 为 `bad87e66f3dc6f9f2f13bdcecd0b11ceda9f4c55096cff93b4a18a50f8323839`。恢复后的 `out` 只含第 3 节的四份夹具。上游源码、工具链和原始镜像从外部只读使用。没有向原 BSP 写入文件。

主分支补充了第 3 节的换行规则，更新了两份属性文件的摘要并移除了 7 个不再需要的备用摘要。主分支一级清单 SHA-256 为 `a78706c20d81827f75d68e096071b612f56397a26d122d816d6af083dcd2f8bc`。17 份历史文件的 Git 对象与原提交 `389f2bc` 一致。检出后可用第 1 节的 `--require-committed` 核对这版源码。旧快照应使用包内自己的清单。

| 检查 | 观察结果 |
| --- | --- |
| 检出和恢复 | 在隔离 Git 仓库分别按 `core.autocrlf=true`、`false` 检出，必需文件检查通过。故意改坏扩容脚本、引导夹具或让 Git 隐藏与 HEAD 的内容差异，检查均能拦截 |
| Linux 依赖与常规测试 | Python 3.12.3、Unicorn 2.1.4。BSP 的 8 项基础检查、1,120 个不同复制来源、20 项增量输入均匹配。恢复 13 项、公开构建 26 项、扩容 4 项、画面读回 4 项、引导 7 项、无线 8 项，共 62 项通过 |
| [真实参考镜像集成测试](../tools/public_build/test_reference_image.py) | 另行启用并通过。流式解压 0.0.1 原包并核对原始镜像，提取 8 项。用原包内三个辅助程序制作临时 ext4，写出启动前缀并回读全部 507 个归档成员。新扩容脚本命中替换摘要，其他三个脚本仍命中原件摘要 |
| BSP 写入演练 | 在临时 BSP 子集上使用五组一次性密钥，完成 1,774 个目标的预检、实际写入、收据校验与回读。没有使用正式私钥，没有编译新辅助程序 |
| 原 RC1 离线复验 | 四份 gzip 的大小和 SHA-256 均匹配第 1 节。独立核对 RC1 前 222,298,112 字节，SHA-256 为 `201a7e4a2ce0193cad88c9a572b67d0b08a21f74f5e3a9dc16366fb21cf5d88c`。引导仿真通过 28 个正常用例、2 个异常用例和 60 次内核交接检查。面板验证覆盖 80 次分派、8 次回退、2 个异常事件，以及 RG28XX 的 8 项 U-Boot、12 项内核检查和两条预览路径 |

WSL 验证串行运行，使用单核 10% 短周期限额，仿真仅延长墙钟超时，保留指令上限。一次主机 CPU 采样为 46.2% 时保护程序中止了仿真。空闲后按相同限额从头重跑通过，完整仿真的全机采样峰值为 40.2%。采样不能覆盖所有瞬时负载，主板电压仍无法读取。

本轮未从头编译 Android、生成新的整卡镜像或复算 RC1 全盘解压摘要。不能据此确认大卡首启、USB 连接、屏幕显示或蓝牙的实机表现。实测结果仍应按机型和卡容量分开记录。
