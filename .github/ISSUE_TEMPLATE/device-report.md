---
name: 设备问题 / Device problem
about: 显示、首启、按键、连接、音视频 / Display, boot, controls, connections or media
title: '[机型 / Model] '
---

请删掉不适用的行。不需要整份日志。 / Skip irrelevant lines. No full logs needed.

- 机型、已知硬件修订 / Model and board revision if known
- 官方、社区或自编、文件名、压缩包 SHA-256 / Official, community or own build, filename and gzip SHA-256
- 新卡、已保存机型或仅本次启动 / Fresh card, saved model or one-time boot
- 最早异常阶段（开机图、选机菜单、加载、Android 桌面或应用）/ First affected stage (splash, selector, loading, Android home or app)
- 步骤、预期和实际表现、复现次数 / Steps, expected vs actual result and frequency
- 外设、主机系统或网络加密类型（如相关）/ Accessory, host OS or network security mode if relevant

显示异常请分别描述各阶段的方向、缺边、重复或黑屏。看不清时请停止操作，勿盲按确认键。
For display issues, describe rotation, cropping, repeats or blank screens by stage. Stop if you cannot see the menu.

已有授权终端时可附只读显示摘要（可选）。 / Optional display summary for an existing authorized shell only. `tools/release/feedback_display_readout.sh`

可附裁剪并脱敏的照片。请勿提交设备标识、帐号、密钥、网络名称、原始日志或系统镜像。
Cropped, redacted photos are welcome. Omit identifiers, accounts, keys, network names, raw logs and images of storage media.
