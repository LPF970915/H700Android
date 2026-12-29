# Pure host tests. No WSL, external programs or load generation.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'guard_h700_host.ps1')
function Confirm-H700Refusal([scriptblock]$Call, [string]$Reason) {
    try { $null = & $Call } catch {
        if ($_.Exception.Message -like "*$Reason*") { return }
        throw
    }
    throw "Guard unexpectedly allowed $Reason"
}
if ((Get-H700UsagePercent @(400,500,7GB) @(490,600,7GB)) -ne 10) { throw 'Idle calculation' }
if ((Get-H700BusyCount 25 1) -ne 2 -or (Get-H700BusyCount 24.9 2) -ne 0) { throw 'Load counter' }
Confirm-H700Refusal { Get-H700BusyCount 25 2 } 'consecutive'
Confirm-H700Refusal { Get-H700BusyCount 50 0 } 'too busy'
Confirm-H700Refusal { Get-H700BusyCount 20 0 -BeforeLaunch } 'too busy'
Confirm-H700Refusal { Get-H700BusyCount ([double]::NaN) 0 } 'Invalid CPU'
Confirm-H700Refusal { Get-H700UsagePercent @(10,50,7GB) @(10,50,7GB) } 'Bad CPU'
Confirm-H700Refusal { Get-H700UsagePercent @(10,50,7GB) @(50,70,7GB) } 'Bad CPU'
Confirm-H700Refusal { Get-H700UsagePercent @(10,50,7GB) @(20,70,5GB) } 'free host RAM'
if (-not (Test-H700HardwareWarning Microsoft-Windows-Kernel-Power 41 1) -or
    -not (Test-H700HardwareWarning Microsoft-Windows-WHEA-Logger 19 3) -or
    -not (Test-H700HardwareWarning Microsoft-Windows-Kernel-Processor-Power 37 3) -or
    -not (Test-H700HardwareWarning disk 153 3) -or
    (Test-H700HardwareWarning Microsoft-Windows-Kernel-Processor-Power 55 4) -or
    (Test-H700HardwareWarning Microsoft-Windows-Kernel-Power 105 4) -or
    (Test-H700HardwareWarning Other 41 1)) { throw 'Event classification' }
Write-Host 'H700 host guard tests passed'
