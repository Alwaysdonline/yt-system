$route = Get-NetRoute -DestinationPrefix "0.0.0.0/0" | Sort-Object RouteMetric | Select-Object -First 1
$ip = (Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 | Select-Object -First 1).IPAddress
if (-not $ip) { Write-Host "Could not find this PC's network address."; exit 1 }
$env:YT_ALLOWED_HOSTS = "127.0.0.1,localhost,$ip"
Write-Host "On this PC:  http://127.0.0.1:8000"
Write-Host "On the phone (same Wi-Fi): http://$ip`:8000"
Set-Location "$PSScriptRoot\app"
& "$PSScriptRoot\.venv\Scripts\python.exe" -m uvicorn ytsys.dashboard:create_app --factory --host 0.0.0.0 --port 8000
