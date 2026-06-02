Remove-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" -Name "CLAUDE_CODE_MODEL" -ErrorAction SilentlyContinue
Remove-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" -Name "ANTHROPIC_API_KEY" -ErrorAction SilentlyContinue
Remove-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" -Name "ANTHROPIC_BASE_URL" -ErrorAction SilentlyContinue

$authToken = [Environment]::GetEnvironmentVariable("ANTHROPIC_AUTH_TOKEN", "User")
if ($authToken) {
    [Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", $authToken, "User")
}

# Broadcast changes
$signature = '[DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint Msg, IntPtr wParam, string lParam, uint fuFlags, uint uTimeout, out IntPtr lpdwResult);'
$type = Add-Type -MemberDefinition $signature -Name "Win32" -Namespace "SendMessage" -PassThru
$result = [IntPtr]::Zero
$type::SendMessageTimeout([IntPtr]0xFFFF, 0x001A, [IntPtr]::Zero, "Environment", 2, 5000, [ref]$result)
