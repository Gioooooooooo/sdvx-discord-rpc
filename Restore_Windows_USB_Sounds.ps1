# Restores the original Windows hardware notification sounds backed up on 2026-11-12.
$ErrorActionPreference = 'Stop'
$backup = Join-Path $PSScriptRoot 'Windows_USB_Sounds_Backup_2026-11-12.json'
$saved = Get-Content -LiteralPath $backup -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($name in @('DeviceConnect','DeviceDisconnect','DeviceFail')) {
    $sub = 'AppEvents\Schemes\Apps\.Default\' + $name + '\.Current'
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($sub, $true)
    if ($null -eq $key) { throw "Cannot open $sub" }
    try { $key.SetValue('', [string]$saved.events.$name, [Microsoft.Win32.RegistryValueKind]::String) }
    finally { $key.Close() }
}
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class SoundSettingRefresh { [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint msg, IntPtr wParam, string lParam, uint flags, uint timeout, out IntPtr result); }'
$result = [IntPtr]::Zero
[void][SoundSettingRefresh]::SendMessageTimeout([IntPtr]0xFFFF, 0x1A, [IntPtr]::Zero, 'AppEvents', 2, 1500, [ref]$result)
Write-Output 'Restored original Windows hardware notification sounds.'
