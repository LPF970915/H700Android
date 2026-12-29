# H700 kernel and device tree reference

This note addresses [device tree request #5](https://github.com/LPF970915/H700Android/issues/5) and [kernel request #13](https://github.com/LPF970915/H700Android/issues/13).

## Which files do I need?

- For an Android build, start with the [product overlay](../build-support/public/overlay/device/roc/roc_os_release_candidate) and [public build instructions](PUBLIC_BUILD.md). The public build takes compiled boot assets from the pinned 0.0.1 image.
- For a board reference, see the [RG35XX H DTS in KNULLI](https://github.com/knulli-cfw/knulli-linux/blob/57afa662009641d181f57241bcc480119b131530/package/boot/uboot-h700/rg35xx-h/boot_package/rg35xx-h.dts). Record the board and revision before comparing it with a ROC OS tree.
- For the blobs shipped in a specific ROC OS version, use the command below. 0.0.4 applies model-specific settings to the U-Boot control tree at boot. A static Android boot DTB alone cannot tell you which panel or USB role Linux received.

## Inspect a release without a device

Run Python 3.11 or newer from the repository root, with an original [release download](PUBLIC_DOWNLOADS.md). Substitute your local file path. Keep the gzip compressed. The [reader](../tools/release/inspect_h700_boot.py) checks the whole gzip SHA-256, boot prefix, kernel and configuration. It reads regular files, never evaluates boot commands, and refuses unrecognized, repacked or experimental images.

```sh
python tools/release/inspect_h700_boot.py ROC_OS_ARM64_ver0.0.1.img.gz
python tools/release/inspect_h700_boot.py ROC_OS_ARM64_ver0.0.4.img.gz --model rg28xx
python tools/release/inspect_h700_boot.py ROC_OS_ARM64_ver0.0.4.img.gz --model rg35xxh --extract-dir my-h700-trees
```

With no output directory the command prints JSON only. Use `--help` for model IDs. Only 0.0.4 accepts `--model`. The optional directory must be new. It contains `kernel.config` and two static DTBs, trimmed to their FDT sizes. If `dtc` is available, inspect them locally.

```sh
dtc -I dtb -O dts my-h700-trees/control.dtb
dtc -I dtb -O dts my-h700-trees/boot.dtb
```

For 0.0.4, expect the following results.

| Source | FDT size | USB0 `usb_port_type` | LCD size before selection |
| --- | ---: | ---: | --- |
| U-Boot control DTB | 139,616 | 0 | 720 × 480 |
| Android boot DTB | 137,600 | 2 | 720 × 480 |

The optional `selected` section describes the LCD properties and Android boot arguments derived from the 0.0.4 selector. For example, `rg28xx` has panel profile 5, native 480 × 640, logical 640 × 480 and 90° rotation. Static values cannot establish the actual framebuffer stride or physical orientation. For execution-level evidence see the [handoff verifier](../tools/boot_selector/twelve_model/verify_final_handoff.py) and [0.0.4 verification notes](GITHUB_FEEDBACK_EVIDENCE_20261226.md). The tested handoff sets USB0 to 0 for device mode. Do not infer host power support from the value in `boot.dtb`.

## How far can I reproduce the kernel?

Both 17,686,536-byte arm64 kernel images embed the same [4.9.170 configuration](../android/h700-android10/device/roc/rgsp/input/kernel/h700-4.9.170.config). The images differ at 4,228 byte positions, all inside the four kernel regions documented in [the panel program builder](../tools/boot_selector/twelve_model/build_panel_programs.py). Use the correct version for module comparisons.

| Object | SHA-256 |
| --- | --- |
| 0.0.1 Image | `3328c2fab9f19f7ea6a80e34b0a76238cf594bc631f77e05fec32f8adabad042` |
| 0.0.4 Image | `62c4feb1650f1c311e79ebfe75a979bac89f3da77f1ab6e46ad46a8924fdb6e6` |
| Extracted configuration | `565948300ae2d0f68a8ec85a18be033cde06ad4c46a988bebf708b9ce35cb119` |

The [H616 / Longan provenance notes](H616_ANDROID10_PROVENANCE_20260902.md) and [kernel ABI tools](../tools/h700_kernel_abi.py) are useful starting points. The exact source revision, vendor patch set, compiler invocation and symbol versions required to regenerate the 0.0.1 Image still need independent verification. A matching configuration alone does not establish a reproducible source build. Keep kernel experiments separate from panel, Wi-Fi and userspace changes.
