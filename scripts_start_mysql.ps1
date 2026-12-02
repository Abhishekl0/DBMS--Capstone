$server = "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqld.exe"
$base = "C:\Program Files\MySQL\MySQL Server 8.4"
$data = Join-Path $env:LOCALAPPDATA "AeroDesk\mysql\data"

if (-not (Test-Path $server)) {
    throw "MySQL Server was not found at $server."
}

$listener = Get-NetTCPConnection -LocalPort 3306 -State Listen -ErrorAction SilentlyContinue
if (-not $listener) {
    $arguments = "--no-defaults --basedir=`"$base`" --datadir=`"$data`" --port=3306 --bind-address=127.0.0.1"
    Start-Process -FilePath $server -WindowStyle Hidden -ArgumentList $arguments
}

for ($attempt = 0; $attempt -lt 15; $attempt++) {
    Start-Sleep -Seconds 1
    $listener = Get-NetTCPConnection -LocalPort 3306 -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        Write-Output "MySQL is ready on 127.0.0.1:3306."
        exit 0
    }
}

throw "MySQL did not become ready. Check whether port 3306 is available."
