# Watch for SDVX to close, then open the locally installed game launcher once.
# No URLs, browser tabs, license changes or repeated launch attempts.
param([switch]$Once)
$ErrorActionPreference = 'Continue'
$launcher = 'C:\Games\SOUND VOLTEX EXCEED GEAR\launcher\modules\launcher.exe'
$folder = Split-Path -Parent $MyInvocation.MyCommand.Path
$log = Join-Path $folder 'SDVX_Quick_Restart.log'
$rpcPython = Join-Path $folder '.venv\Scripts\pythonw.exe'
$rpcScript = Join-Path $folder 'sdvx_rpc.py'
$mutex = New-Object System.Threading.Mutex($false, 'Local\SDVXQuickRestartWatcher')
$owned = $false
try {
    $owned = $mutex.WaitOne(0)
    if (-not $owned) { exit 0 }
    function Log([string]$msg) {
        Add-Content -LiteralPath $log -Value ("{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg) -Encoding UTF8
    }
    Log 'Watcher started. Local launcher only; browser automation disabled.'
    $wasRunning = $null -ne (Get-Process -Name 'sv6c' -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($wasRunning) { Log 'SDVX is already running; waiting for it to close.' }
    $lastLaunched = [datetime]::MinValue
    $lastRpcCheck = [datetime]::MinValue
    $lastRpcLaunch = [datetime]::MinValue
    while ($true) {
        # SDVX's Discord RPC is a separate background app. Restore it if it
        # exits unexpectedly, but avoid duplicate instances or restart storms.
        $now = Get-Date
        if (($now - $lastRpcCheck).TotalSeconds -ge 10) {
            $lastRpcCheck = $now
            try {
                $rpcProcesses = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='pythonw3.13.exe' OR Name='python.exe' OR Name='python3.13.exe'" -ErrorAction Stop |
                    Where-Object { $_.CommandLine -and $_.CommandLine.IndexOf($rpcScript, [System.StringComparison]::OrdinalIgnoreCase) -ge 0 })
                if ($rpcProcesses.Count -eq 0 -and ($now - $lastRpcLaunch).TotalSeconds -ge 30) {
                    $lastRpcLaunch = $now
                    if ((Test-Path -LiteralPath $rpcPython) -and (Test-Path -LiteralPath $rpcScript)) {
                        $rpcProc = Start-Process -FilePath $rpcPython -WorkingDirectory $folder -ArgumentList ('"' + $rpcScript + '"') -WindowStyle Hidden -PassThru -ErrorAction Stop
                        Log ('Discord RPC was not running; started PID ' + $rpcProc.Id)
                    } else {
                        Log 'Discord RPC files missing; unable to restart.'
                    }
                }
            } catch {
                Log ('Discord RPC watchdog error: ' + $_.Exception.Message)
            }
        }
        $running = $null -ne (Get-Process -Name 'sv6c' -ErrorAction SilentlyContinue | Select-Object -First 1)
        if ($running -and -not $wasRunning) {
            Log 'SDVX session detected.'
        }
        if (-not $running -and $wasRunning) {
            if (((Get-Date) - $lastLaunched).TotalSeconds -ge 30) {
                Log 'SDVX exited. Starting local launcher.exe once.'
                if (Test-Path -LiteralPath $launcher) {
                    try {
                        $proc = Start-Process -FilePath $launcher -WorkingDirectory (Split-Path $launcher) -PassThru -ErrorAction Stop
                        Log ('Started local launcher PID ' + $proc.Id)
                    } catch {
                        Log ('Local launcher failed: ' + $_.Exception.Message)
                    }
                } else {
                    Log ('Local launcher not found: ' + $launcher)
                }
                $lastLaunched = Get-Date
            }
            if ($Once) { break }
        }
        $wasRunning = $running
        Start-Sleep -Milliseconds 500
    }
} finally {
    if ($owned) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
