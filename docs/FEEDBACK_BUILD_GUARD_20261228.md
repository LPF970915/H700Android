# 反馈测试镜像的主机限载

2026-12-28（北京时间）　适用于本地 PowerShell 7、WSL 2 和本仓库的 `H700Feedback*` 目标。

Windows 在旧配额下的一次选机菜单回放期间非正常重启。系统随后记录了事件 41 和 6008，事件 41 的 BugcheckCode 和 PowerButtonTimestamp 均为 0。相邻时间内未找到能解释这次重启的 WHEA 记录。仅凭这些值无法确定电源、过热、软件停顿或其他原因。详见[微软对事件 41 的解释](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/event-id-41-restart)。

本机没有可用的主板电压读数。脚本不写 BIOS、频率、电压、电源计划或风扇参数。掌机的电池读数不代表主机供电。限载只能降低影响，不能排除电源瞬态或保证主机稳定。

## 实际执行顺序

1. 统一使用 [PowerShell 入口](../tools/build_h700_low_pressure.ps1)。反馈目标一次只运行一个。普通预览省略 `-Execute`，不会启动 WSL。反馈目标单独收紧配额，其他目标仍使用原约束。
2. [Windows 监测](../tools/guard_h700_host.ps1)用 [GetSystemTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes) 计算全机忙碌时间占比。启动前约每 2 秒采一次，连续 3 次均低于 20%，可用内存不少于 6 GiB，工作盘可用空间不少于 40 GiB，才启动一次临时服务。
3. 反馈任务合计按单个逻辑核的 10% 限制。服务可在 CPU 0 和 1 上调度，合用每 10 毫秒 1 毫秒的时间预算。仍使用单任务构建、nice 19、空闲 I/O 调度、5 GiB 内存高水位、6 GiB 硬上限和 512 MiB 交换上限。配额只覆盖该服务和它的子进程。参考 [systemd 资源控制](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html)与[内核 cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html)。
4. [Linux 监测](../tools/guard_h700_build.py)回读 `cpu.max` 两个值 1000 和 10000、CPU 集合、权重、优先级、内存和交换上限。收到 Windows 端持续信号才会调用 [Shell 构建入口](../tools/build_h700_low_pressure.sh)。若源卷提供 ext4 错误计数，也要求其为零。不会挂载或修复任何磁盘。
5. 运行中继续按约 2 秒检查全机负载、可用内存和新增事件。单次使用率达到 50%、连续三次达到 25%、新增 WHEA、内核电源或所列磁盘警告、计数或日志读取失败时停止。连续无信号 12 秒、信号中断或配额发生变化也会终止本次服务。约每分钟记录资源摘要。阈值是本次选用的保守停止条件，不代表硬件安全线。

## 离线模拟的时间预算

单核总配额下降后，首轮选机回放在 `Bounded hook failed to return` 处停止。此前已完成上一版的系统分区与应用检查，还未写出新镜像。[Unicorn 2.1.4 的 C 接口](https://github.com/unicorn-engine/unicorn/blob/2.1.4/include/unicorn/unicorn.h#L956-L963)按微秒接受超时值，[内部计时线程](https://github.com/unicorn-engine/unicorn/blob/2.1.4/uc.c#L958-L986)在任务被限流的时间里仍会计时。

[反馈回放入口](../tools/release/build_feedback.py)在核实受控服务的实际配额后，仅在当前测试进程内将同时设有超时和指令上限的模拟调用的等待时间乘 10。指令数、机器返回、寄存器、面板事件、原有断言和整项 3 小时上限保持不变。每次回放后查询超时标志，退出时恢复原调用。预检用两条 ARM 空指令和一条指令的上限检查停止位置。日志中的 `EMU_COMPLETE` 给出调用数、超出旧等待时间的次数和最长耗时。

### GPT 回放的单次计时

RC1 首次独立复验时，[普通文件分区测试](../tools/source64/storage/replay_gpt.py)在 QEMU 执行 `--apply` 时超过 5 秒墙钟时间。这个数包含调度等待，单核 10% 配额下 5 秒通常只允许任务使用约 0.5 秒 CPU。未给出完成标志的本次复验不计为通过。

未启用受控入口时，测试仍等待最多 5 秒。只有提供受控标志且实际服务限额核对通过时，单次等待才可放宽至 50 秒。每次返回后核对累计子进程 CPU 时间，超过 5 秒判失败。全部 52 次调用仍检查退出码、目标位置、写入及异常拒绝行为。此调整仅用于主机侧的测试，不影响镜像内扩容程序或实机首启超时。

另一次复验的监测日志在第 1,840 秒结束，没有完整退出记录，该次同样不计为通过。随后复查主机运行时长及事件记录，未见新增异常重启或硬件告警。重新从压缩包独立解包验证通过，耗时约 36 分钟，CPU 累计用时 215.029 秒。52 次 GPT 模拟中，最长单次墙钟时间为 0.27 秒，最高 CPU 时间为 0.03 秒。三个约 128 GB 的普通文件均只扩容一次，二次启动没有重复扩容。

## 本地复查

在项目根目录运行。前一条只检查主机判断逻辑，后一条在真实 cgroup 内验证限制和监测链路，随后退出。空载检查不会编译或生成镜像。

```powershell
./tools/test_h700_host_guard.ps1
./tools/build_h700_low_pressure.ps1 -Targets H700FeedbackTests -CheckLimitsOnly -Execute
```

空载检查要看到 `H700_GUARD_CHECK_COMPLETE=1` 和 `GUARD_HOST_COMPLETE`。实际任务另要求 `LOW_PRESSURE_COMPLETE`、`GUARD_FINISHED`、`GUARD_HOST_COMPLETE` 及正常退出。完整合包和独立读回分别执行，核对输出的压缩包 SHA-256，读回报告还应包含原始 IMG 哈希和存储回放结果。

遇到保护中止时保留这一次的日志和失败记录。脚本不会自动续跑，不会把残缺包交给下游。若再发生意外关机，先停止本机的构建和模拟负载，确认主机状况后再决定下一步。

## 这次合包的保护记录

12 月 28 日（北京时间）两次试跑分别在压缩包读回和应用编译时触发全机繁忙保护。对应的单次采样为 78.7% 和 81.5%。第一次中止前，构建服务在 3,142 秒内累计使用 312.609 秒 CPU 时间，第二次在 122 秒内使用 12.263 秒。两次都没有完成凭据，产物不进入校验目录。

停止构建后仍观察到全机使用率达到 97.7%。这些数据不能确定各次峰值或早先重启的原因。后续先观察约五分钟的空闲情况，复查系统事件和可用内存，再从已验证的上一版重新开始。没有放宽停止条件，也没有关闭其他应用。
