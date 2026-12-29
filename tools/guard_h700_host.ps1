# Windows-side guard for the low-pressure feedback targets. Only reports OS
# load, available memory and selected System events. No voltage inference.
function Initialize-H700HostCounters {
    if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'Use PowerShell 7 for the guarded build' }
    if ('H700Guard.Counters' -as [type]) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace H700Guard {
    public static class Counters {
        [DllImport("kernel32.dll", SetLastError=true)]
        static extern bool GetSystemTimes(out long idle, out long kernel, out long user);
        [StructLayout(LayoutKind.Sequential)]
        struct Memory {
            public uint Length, Load;
            public ulong Total, Free, Page, FreePage, Virtual, FreeVirtual, Extended;
        }
        [DllImport("kernel32.dll", SetLastError=true)]
        static extern bool GlobalMemoryStatusEx(ref Memory memory);
        public static long[] Read() {
            long idle, kernel, user;
            Memory m = new Memory();
            m.Length = (uint)Marshal.SizeOf(typeof(Memory));
            if (!GetSystemTimes(out idle, out kernel, out user) || !GlobalMemoryStatusEx(ref m))
                throw new InvalidOperationException("Cannot read host counters");
            return new long[]{idle, kernel + user, (long)m.Free};
        }
    }
}
'@
}

function Get-H700UsagePercent([long[]]$Before, [long[]]$After) {
    $total = $After[1] - $Before[1]
    $idle = $After[0] - $Before[0]
    if ($total -le 0 -or $idle -lt 0 -or $idle -gt $total) { throw 'Bad CPU sample' }
    if ($After[2] -lt 6GB) { throw 'Less than 6 GiB of free host RAM' }
    return [math]::Round(100 * ($total - $idle) / $total, 1)
}

function Get-H700BusyCount([double]$Usage, [int]$Consecutive, [switch]$BeforeLaunch) {
    if ($Usage -lt 0 -or $Usage -gt 100 -or [double]::IsNaN($Usage)) { throw 'Invalid CPU reading' }
    if ($Usage -ge 50 -or ($BeforeLaunch -and $Usage -ge 20)) { throw "Host too busy ($Usage%)" }
    if ($Usage -lt 25) { return 0 }
    if ($Consecutive -ge 2) { throw 'Host was at least 25% busy for three consecutive samples' }
    return $Consecutive + 1
}

function Test-H700HardwareWarning([string]$Provider, [int]$Id, [int]$Level) {
    if ($Provider -eq 'Microsoft-Windows-Kernel-Processor-Power' -and $Id -eq 37) { return $true }
    return $Level -in 1,2,3 -and $Provider -in @(
        'Microsoft-Windows-WHEA-Logger', 'Microsoft-Windows-Kernel-Power',
        'Microsoft-Windows-Kernel-Processor-Power', 'disk', 'stornvme', 'storahci',
        'Ntfs', 'Microsoft-Windows-Ntfs', 'volmgr', 'Microsoft-Windows-Storage-Storport'
    )
}

function Get-H700SystemCursor([long]$Previous = 0) {
    $query = [System.Diagnostics.Eventing.Reader.EventLogQuery]::new(
        'System', [System.Diagnostics.Eventing.Reader.PathType]::LogName)
    $query.ReverseDirection = $true
    $reader = [System.Diagnostics.Eventing.Reader.EventLogReader]::new($query)
    try {
        $latest = 0L
        for ($i = 0; $i -lt 512; $i++) {
            $record = $reader.ReadEvent()
            if (-not $record) { break }
            try {
                if (-not $latest) { $latest = [long]$record.RecordId }
                if ($Previous -eq 0 -or $record.RecordId -eq $Previous) { return $latest }
                if ($record.RecordId -lt $Previous) { break }
                if (Test-H700HardwareWarning $record.ProviderName $record.Id $record.Level) {
                    throw "Host warning $($record.ProviderName) $($record.Id)"
                }
            } finally { $record.Dispose() }
        }
        throw 'System event monitoring lost its place'
    } finally { $reader.Dispose() }
}

function Invoke-H700GuardedBuild([string[]]$Arguments, [string]$Log, [switch]$ProbeOnly) {
    Initialize-H700HostCounters
    $cursor = Get-H700SystemCursor
    $last = [H700Guard.Counters]::Read()
    for ($i = 0; $i -lt 3; $i++) {
        Start-Sleep -Seconds 2
        $now = [H700Guard.Counters]::Read()
        $load = Get-H700UsagePercent $last $now
        Write-Host "HOST_PREFLIGHT cpu_pct=$load ram_free_MiB=$([math]::Floor($now[2]/1MB))"
        $null = Get-H700BusyCount $load 0 -BeforeLaunch
        $last = $now
    }
    $cursor = Get-H700SystemCursor $cursor
    $encoding = [Text.UTF8Encoding]::new($false)
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = Join-Path $env:WINDIR 'System32\wsl.exe'
    foreach ($param in $Arguments) { $info.ArgumentList.Add($param) }
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $info.RedirectStandardOutput = $info.RedirectStandardError = $true
    $info.StandardInputEncoding = $info.StandardOutputEncoding = $info.StandardErrorEncoding = $encoding
    $writer = [IO.StreamWriter]::new([IO.File]::Open($Log, 'CreateNew', 'Write', 'Read'), $encoding)
    $writer.AutoFlush = $true
    $proc = $null
    try {
        $proc = [Diagnostics.Process]::Start($info)
        $readers = @($proc.StandardOutput, $proc.StandardError)
        $lines = @($readers[0].ReadLineAsync(), $readers[1].ReadLineAsync())
        $busy = 0
        $peak = 0
        $count = 0
        $next = 0
        $watch = [Diagnostics.Stopwatch]::StartNew()
        $marker = $false
        $closed = $false
        while ($true) {
            # Drain both pipes even on a failure. Cap each batch so runaway
            # logging cannot prevent the next host check.
            for ($stream = 0; $stream -lt 2; $stream++) {
                for ($n = 0; $n -lt 128 -and $null -ne $lines[$stream] -and $lines[$stream].IsCompleted; $n++) {
                    $line = $lines[$stream].GetAwaiter().GetResult()
                    if ($null -eq $line) { $lines[$stream] = $null; break }
                    $writer.WriteLine($line)
                    Write-Host $line
                    if ($ProbeOnly) {
                        if ($line -ceq 'H700_GUARD_CHECK_COMPLETE=1') { $marker = $true; $closed = $true }
                    } else {
                        if ($line -cmatch '^LOW_PRESSURE_COMPLETE=') { $marker = $true }
                        if ($line -cmatch '^GUARD_FINISHED ') { $closed = $true }
                    }
                    $lines[$stream] = $readers[$stream].ReadLineAsync()
                }
            }
            if ($proc.HasExited -and $null -eq $lines[0] -and $null -eq $lines[1]) { break }
            if ($watch.ElapsedMilliseconds -ge $next -and -not $proc.HasExited) {
                if ($next -gt 0) {
                    if ($watch.ElapsedMilliseconds -gt $next + 8000) { throw 'Missed monitoring deadline' }
                    $now = [H700Guard.Counters]::Read()
                    $load = Get-H700UsagePercent $last $now
                    $last = $now
                    $busy = Get-H700BusyCount $load $busy
                    $cursor = Get-H700SystemCursor $cursor
                    $peak = [math]::Max([double]$peak, [double]$load)
                    $count++
                    if ($count % 30 -eq 0) {
                        if ([IO.DriveInfo]::new('D').AvailableFreeSpace -lt 40GB) { throw 'Low workspace space' }
                        $writer.WriteLine("GUARD_HOST samples=$count cpu_pct=$load peak_pct=$peak ram_free_MiB=$([math]::Floor($now[2]/1MB))")
                    }
                }
                if (-not $closed) {
                    $proc.StandardInput.Write('+')
                    $proc.StandardInput.Flush()
                }
                $next = $watch.ElapsedMilliseconds + 2000
            }
            Start-Sleep -Milliseconds 200
        }
        if ($proc.ExitCode -ne 0 -or -not $marker -or -not $closed) {
            throw "Guarded run incomplete (exit $($proc.ExitCode))"
        }
        $null = Get-H700SystemCursor $cursor
        $summary = "GUARD_HOST_COMPLETE samples=$count peak_pct=$peak"
        $writer.WriteLine($summary)
        Write-Host $summary
    } catch {
        $writer.WriteLine("GUARD_STOP=$($_.Exception.Message)")
        throw
    } finally {
        if ($null -ne $proc) {
            # EOF stops the guard, which owns only its own systemd service.
            try { $proc.StandardInput.Close() } catch {}
            if (-not $proc.HasExited) { $null = $proc.WaitForExit(15000) }
            $proc.Dispose()
        }
        $writer.Dispose()
    }
}
