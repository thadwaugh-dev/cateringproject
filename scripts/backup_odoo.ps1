# Nightly full backup of the CateringOps Odoo database and filestore.
# Reads host, port, user, and data_dir from odoo.conf. Does not print passwords,
# Stripe keys, or any other secret values from that file.
#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$ConfPath = "C:\Program Files\Odoo 18.0.20260830\server\odoo.conf",
    [string]$BackupRoot = "C:\OdooBackups",
    [string]$DbName = "",
    [int]$Keep = 14
)

$ErrorActionPreference = "Stop"
$script:LogPath = $null

function Protect-LogText {
    param([string]$Text)
    if (-not $Text) { return "" }
    $Text = [regex]::Replace($Text, '(?i)(password|passwd|secret|token|pwd)\s*=\s*\S+', '$1=[redacted]')
    $Text = [regex]::Replace($Text, '(?i)\b(sk|rk)_(live|test)_[A-Za-z0-9]+', '[redacted]')
    return $Text
}

function Write-Log {
    param([string]$Message)
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), (Protect-LogText $Message)
    if ($script:LogPath) {
        Add-Content -LiteralPath $script:LogPath -Value $line -Encoding UTF8
    }
    Write-Host $line
}

function Read-OdooOptions {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "odoo.conf was not found at $Path"
    }
    $inOptions = $false
    $opts = @{}
    foreach ($line in Get-Content -LiteralPath $Path) {
        $trim = $line.Trim()
        if (-not $trim -or $trim.StartsWith("#") -or $trim.StartsWith(";")) { continue }
        if ($trim -match '^\[(.+)\]\s*$') {
            $inOptions = ($Matches[1].Trim().ToLower() -eq "options")
            continue
        }
        if (-not $inOptions) { continue }
        if ($trim -match '^([^=]+?)\s*=\s*(.*)$') {
            $key = $Matches[1].Trim()
            $val = $Matches[2].Trim()
            if ($val.Length -ge 2 -and $val.StartsWith('"') -and $val.EndsWith('"')) {
                $val = $val.Substring(1, $val.Length - 2)
            }
            $opts[$key] = $val
        }
    }
    return $opts
}

function Test-ConfFalse {
    param([string]$Value)
    return [string]::IsNullOrWhiteSpace($Value) -or $Value -eq "False" -or $Value -eq "false" -or $Value -eq "None"
}

function Find-PgDump {
    param([string]$ConfFile)
    $serverDir = Split-Path -Parent $ConfFile
    $installRoot = Split-Path -Parent $serverDir
    $candidates = @(
        (Join-Path $installRoot "PostgreSQL\bin\pg_dump.exe"),
        (Join-Path $installRoot "postgresql\bin\pg_dump.exe"),
        (Join-Path $installRoot "pgsql\bin\pg_dump.exe"),
        (Join-Path $serverDir "PostgreSQL\bin\pg_dump.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    $cmd = Get-Command pg_dump.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "pg_dump.exe was not found under the Odoo install or on PATH."
}

$dumpOk = $false
try {
    New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null
    $script:LogPath = Join-Path $BackupRoot "backup.log"
    Write-Log "Backup started."

    $opts = Read-OdooOptions -Path $ConfPath
    foreach ($key in @("db_host", "db_port", "db_user", "db_name", "data_dir", "http_port")) {
        if ($opts.ContainsKey($key)) {
            Write-Log ("conf {0}={1}" -f $key, $opts[$key])
        }
    }

    $dbHost = "localhost"
    if ($opts.ContainsKey("db_host") -and -not (Test-ConfFalse $opts["db_host"])) {
        $dbHost = $opts["db_host"]
    }
    $dbPort = "5432"
    if ($opts.ContainsKey("db_port") -and -not (Test-ConfFalse $opts["db_port"])) {
        $dbPort = $opts["db_port"]
    }
    if (-not $opts.ContainsKey("db_user") -or (Test-ConfFalse $opts["db_user"])) {
        throw "db_user is missing from odoo.conf."
    }
    if (-not $opts.ContainsKey("db_password") -or (Test-ConfFalse $opts["db_password"])) {
        throw "db_password is missing from odoo.conf. The password was not printed."
    }
    $dbUser = $opts["db_user"]
    $dbPassword = $opts["db_password"]

    if ($DbName) {
        $database = $DbName
    }
    elseif ($opts.ContainsKey("db_name") -and -not (Test-ConfFalse $opts["db_name"])) {
        $database = $opts["db_name"]
    }
    else {
        $database = "CateringOps"
        Write-Log "db_name is not set in odoo.conf. Using CateringOps."
    }
    if ($database -notmatch '^[A-Za-z0-9_]+$') {
        throw "Database name is not a plain identifier. Refusing to continue."
    }

    if (-not $opts.ContainsKey("data_dir") -or (Test-ConfFalse $opts["data_dir"])) {
        throw "data_dir is missing from odoo.conf. Set it, then run this script again."
    }
    $dataDir = $opts["data_dir"]
    $fileStore = Join-Path $dataDir ("filestore\" + $database)
    if (-not (Test-Path -LiteralPath $fileStore)) {
        throw "Filestore folder was not found: $fileStore"
    }

    $pgDump = Find-PgDump -ConfFile $ConfPath
    Write-Log "Using pg_dump at $pgDump"

    $stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
    $dest = Join-Path $BackupRoot ("{0}-{1}" -f $database, $stamp)
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $dumpFile = Join-Path $dest "database.dump"
    $zipFile = Join-Path $dest "filestore.zip"

    $env:PGPASSWORD = $dbPassword
    & $pgDump --host=$dbHost --port=$dbPort --username=$dbUser --format=custom --file=$dumpFile --no-password $database
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump failed with exit code $LASTEXITCODE"
    }
    $dumpItem = Get-Item -LiteralPath $dumpFile
    if ($dumpItem.Length -le 0) {
        throw "pg_dump wrote an empty file."
    }
    Write-Log ("Database dump bytes: {0}" -f $dumpItem.Length)

    if (Test-Path -LiteralPath $zipFile) { Remove-Item -LiteralPath $zipFile -Force }
    Compress-Archive -Path (Join-Path $fileStore "*") -DestinationPath $zipFile -CompressionLevel Optimal
    $zipItem = Get-Item -LiteralPath $zipFile
    if ($zipItem.Length -le 0) {
        throw "Filestore archive is empty."
    }
    Write-Log ("Filestore archive bytes: {0}" -f $zipItem.Length)
    Write-Log "Backup folder: $dest"

    $folders = @(Get-ChildItem -LiteralPath $BackupRoot -Directory | Where-Object { $_.Name -like "$database-*" } | Sort-Object Name)
    if ($folders.Count -gt $Keep) {
        $remove = $folders | Select-Object -First ($folders.Count - $Keep)
        foreach ($old in $remove) {
            Remove-Item -LiteralPath $old.FullName -Recurse -Force
            Write-Log "Removed old backup $($old.Name)"
        }
    }
    $dumpOk = $true
    Write-Log "Backup finished."
}
catch {
    Write-Log ("FAILED: {0}" -f (Protect-LogText $_.Exception.Message))
    exit 1
}
finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

if (-not $dumpOk) { exit 1 }
exit 0
