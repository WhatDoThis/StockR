# StockR: Windows 예약 작업 "StockR-Wake" 가 평일 06:35 에 PC 를 절전에서 깨운 뒤 실행.
# 깨우기 타이머로 깨어난 PC 는 입력이 없으면 약 2분 뒤 다시 절전에 들어가므로,
# 일일 실행(06:50 시작, 08:00 마감)이 끝날 때까지 절전만 막는다. 화면은 켜지 않는다.
# 사용: powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File keep_awake.ps1 [-Minutes 85]
param([int]$Minutes = 85)

Add-Type -Namespace StockR -Name Power -MemberDefinition @'
[DllImport("kernel32.dll")]
public static extern uint SetThreadExecutionState(uint esFlags);
'@

$ES_CONTINUOUS = [uint32]2147483648      # 0x80000000
$ES_SYSTEM_REQUIRED = [uint32]1          # 0x00000001
$log = Join-Path $PSScriptRoot "wake.log"
$start = Get-Date
"$($start.ToString('yyyy-MM-dd HH:mm:ss')) 깨어남, $Minutes 분 절전 방지 시작" | Out-File -Append -Encoding utf8 $log
try {
    [void][StockR.Power]::SetThreadExecutionState($ES_CONTINUOUS -bor $ES_SYSTEM_REQUIRED)
    Start-Sleep -Seconds ($Minutes * 60)
}
finally {
    [void][StockR.Power]::SetThreadExecutionState($ES_CONTINUOUS)
    "$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss')) 절전 방지 해제" | Out-File -Append -Encoding utf8 $log
}
