[CmdletBinding()]
param(
    [string]$Distro = 'Ubuntu',
    [string]$SourceRoot = '/home/lpf/h700-android10/android',
[ValidateSet('systemimage', 'vendorimage', 'ramdisk', 'adbd', 'vold', 'services', 'Settings', 'SettingsIntelligence', 'SystemUI', 'MediaProvider', 'LatinIME', 'LeanbackIME', 'Calendar', 'DocumentsUI', 'RGSPLauncher', 'RGSPNavigation', 'H700Apps', 'H700Navigation', 'H700NavigationFix', 'H700FeedbackTests', 'H700FeedbackCandidate', 'H700FeedbackAndroid', 'H700FeedbackImeTests', 'H700FeedbackBtApp', 'H700FeedbackChargerTests', 'H700FeedbackProbe', 'H700FeedbackBtVendor', 'H700FeedbackRadio', 'H700FeedbackBtStack', 'H700FeedbackVerify', 'H700FeedbackPortrait', 'H700FeedbackMedia', 'H700FeedbackMediaVerify', 'H700FeedbackWebView', 'H700FeedbackWebViewVerify', 'H700FeedbackHdmi', 'H700FeedbackHdmiVerify', 'H700FeedbackBt', 'H700FeedbackBtVerify', 'H700FeedbackCharger', 'H700FeedbackChargerVerify', 'H700FeedbackIme', 'H700FeedbackImeVerify', 'H700FeedbackCombo', 'H700FeedbackComboVerify', 'H700FeedbackDefaults', 'H700FeedbackCombo2', 'H700FeedbackCombo2Verify', 'H700FeedbackRC1', 'H700FeedbackRC1Verify', 'H700Input', 'H700KernelInput', 'H700Lid', 'H700Rotation', 'H700RotationFramework', 'H700ReleaseImage', 'H700ReleaseImageMT', 'H700Arm64Feasibility', 'H700Arm64Isolated', 'H700DualAbiWindow', 'H700DualAbiBoot', 'H700DualAbiImage', 'H700DualAbiAudit', 'H700DualAbiBootEntry', 'H700DualAbiEntryImage', 'H700DualAbiHandoff', 'H700DualAbiHandoffImage', 'H700DualAbiTestNavigation', 'H700DualAbiTestImage', 'H700DualAbiTestAudit', 'H700DualAbiInteraction', 'H700DualAbiParity', 'H700DualAbiParityApps', 'H700DualAbiParityUi', 'H700DualAbiParityServices', 'H700DualAbiParityVold', 'H700DualAbiParityOverlay', 'H700DualAbiParityLinkage', 'H700DualAbiParityVoldAudit', 'H700DualAbiParitySettingsApi', 'H700DualAbiParityPayload', 'H700DualAbiParityStage', 'H700DualAbiParityFinal', 'H700DualAbiParitySeal', 'H700DualAbiParityImage', 'H700DualAbiDefaultsStage', 'H700DualAbiDefaultsImage', 'H700AyaspaceInspect', 'H700AyaspaceCompat', 'H700QsBrightness', 'H700ReadinessBuild', 'H700ReadinessStage', 'H700ReadinessBrandingAudit', 'H700Source64Prepare', 'H700Source64Graph', 'H700Source64Build', 'H700Source64Audit', 'H700Source64Card', 'H700Source64CardAudit', 'H700ReleasePrep', 'H700SourceInventory', 'H700BuildManifest', 'H700ReleaseKeys', 'H700UserPrepare', 'H700UserGraph', 'H700UserBuild', 'H700UserSigningProbe', 'H700FinalizationProbe', 'rgsp_vsync_probe', 'rgsp_egl_import_probe', 'hwcomposer.cupid', 'libsurfaceflinger', 'PermissionController')]
    [string[]]$Targets = @('systemimage', 'vendorimage', 'ramdisk'),
    [string]$FeedbackSha256 = '',
    [switch]$CheckLimitsOnly,
    [switch]$Execute
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($SourceRoot -notmatch '^/home/lpf/[a-zA-Z0-9/_-]+$') { throw 'Unexpected Android source path' }
$feedbackEnv = @()
$guarded = @($Targets | Where-Object { $_ -like 'H700Feedback*' }).Count -gt 0
if ($guarded -and $Targets.Count -ne 1) { throw 'Run exactly one feedback target per guarded invocation' }
if ($CheckLimitsOnly -and (-not $guarded -or $FeedbackSha256)) { throw 'Check limits with a single feedback test target and no image' }
if ($Targets.Count -eq 1 -and $Targets[0] -in @('H700FeedbackVerify', 'H700FeedbackPortrait', 'H700FeedbackMedia', 'H700FeedbackMediaVerify', 'H700FeedbackWebView', 'H700FeedbackWebViewVerify', 'H700FeedbackHdmi', 'H700FeedbackHdmiVerify', 'H700FeedbackBt', 'H700FeedbackBtVerify', 'H700FeedbackCharger', 'H700FeedbackChargerVerify', 'H700FeedbackIme', 'H700FeedbackImeVerify', 'H700FeedbackCombo', 'H700FeedbackComboVerify', 'H700FeedbackDefaults', 'H700FeedbackCombo2', 'H700FeedbackCombo2Verify', 'H700FeedbackRC1', 'H700FeedbackRC1Verify')) {
    if ($FeedbackSha256 -cnotmatch '\A[0-9a-f]{64}\z') { throw 'Expected the lowercase gzip SHA-256 in -FeedbackSha256' }
    $feedbackEnv = @("--setenv=H700_FEEDBACK_SHA256=$FeedbackSha256")
} elseif ($FeedbackSha256) {
    throw 'Unexpected -FeedbackSha256 for this build'
}
$os = Get-CimInstance Win32_OperatingSystem
if ($os.FreePhysicalMemory -lt 6GB / 1KB) { throw 'Need at least 6 GiB free host RAM' }
if ((Get-PSDrive D).Free -lt 40GB) { throw 'Need at least 40 GiB free on D:' }
$unit = 'h700-low-pressure-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$linuxRoot = '/mnt/' + $root.Substring(0,1).ToLowerInvariant() + ($root.Substring(2) -replace '\\','/')
$quota = @('--property=CPUQuota=100%')
$launch = @('/bin/bash', "$linuxRoot/tools/build_h700_low_pressure.sh", $SourceRoot) + $Targets
if ($guarded) {
    $quota = @('--property=CPUQuota=10%', '--property=CPUQuotaPeriodSec=10ms', '--property=CPUWeight=1')
    $mode = if ($CheckLimitsOnly) { 'check' } else { 'run' }
    $launch = @('/usr/bin/python3', '-B', "$linuxRoot/tools/guard_h700_build.py", $mode, $SourceRoot) + $Targets
    $unit += '-' + [guid]::NewGuid().ToString('N').Substring(0,8)
}
$argsList = @(
    '-d', $Distro, '-u', 'root', '--',
    'systemd-run', "--unit=$unit", '--wait', '--pipe', '--collect',
    '--service-type=exec', '--uid=lpf'
) + $quota + @(
    '--property=AllowedCPUs=0-1',
    '--property=MemoryHigh=5G', '--property=MemoryMax=6G',
    '--property=MemorySwapMax=512M', '--property=OOMPolicy=stop',
    '--property=Nice=19', '--property=IOSchedulingClass=idle',
    # Old Soong/Go can exceed 512 OS threads while enumerating the source tree.
    # Keep the CPU and memory quotas; permit its I/O-blocked worker threads.
    '--property=TasksMax=2048', '--property=RuntimeMaxSec=3h',
    '--property=KillMode=control-group'
) + $feedbackEnv + @(
    '/usr/bin/taskset', '-c', '0,1'
) + $launch
if (@($argsList | Where-Object { $_ -isnot [string] }).Count) { throw 'Invalid build argument list' }
Write-Host "BUILD_UNIT=$unit"
if ($guarded) {
    Write-Host "GUARDED=$mode CPU 0-1, aggregate 1 ms per 10 ms, -j1, RAM 6 GiB, swap 512 MiB, nice 19, idle I/O"
} else {
    Write-Host 'LIMITS: CPU 0-1; aggregate 1 core; -j1; RAM 6 GiB; swap 512 MiB; nice 19; idle I/O'
}
if (-not $Execute) {
    Write-Host 'DRY_RUN: pass -Execute to build; no build started'
    return
}
$logDir = Join-Path $root 'out/logs/build'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir "$unit.log"
if ($guarded) {
    . (Join-Path $PSScriptRoot 'guard_h700_host.ps1')
    Write-Host "BUILD_LOG=$log"
    Invoke-H700GuardedBuild -Arguments $argsList -Log $log -ProbeOnly:$CheckLimitsOnly
    return
}
& wsl.exe @argsList 2>&1 | Tee-Object -FilePath $log
$rc = $LASTEXITCODE
Write-Host "BUILD_LOG=$log"
if ($rc -ne 0 -or -not (Select-String -LiteralPath $log -Pattern '^LOW_PRESSURE_COMPLETE=' -Quiet)) {
    throw "Low-pressure build incomplete (exit $rc); completion marker missing or build failed; resource limits were not relaxed"
}
