# StockR: 평일 06:35 PC 깨우기 Windows 예약 작업 "StockR-Wake" 등록 (현재 사용자, 관리자 권한 불필요).
# 해제: Unregister-ScheduledTask -TaskName StockR-Wake -Confirm:$false
$script = Join-Path $PSScriptRoot "keep_awake.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" -Minutes 85"
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At "06:35"
$settings = New-ScheduledTaskSettingsSet -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "StockR-Wake" -Description "StockR 일일 실행(06:50) 전 PC 깨우기·절전 방지 (C:\Project\StockR\tools\wake)" `
    -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
$t = Get-ScheduledTask -TaskName "StockR-Wake"
$i = Get-ScheduledTaskInfo -TaskName "StockR-Wake"
"등록: {0} / 상태 {1} / 깨우기 {2} / 다음 실행 {3:yyyy-MM-dd HH:mm}" -f $t.TaskName, $t.State, $t.Settings.WakeToRun, $i.NextRunTime
