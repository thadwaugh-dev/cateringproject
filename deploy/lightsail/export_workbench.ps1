# Dump CateringOps and the filestore on the Windows workbench.
# Reads paths from odoo.conf. Does not print the database password or the Stripe key.
#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$ConfPath = "C:\Program Files\Odoo 18.0.20260830\server\odoo.conf",
    [string]$OutDir = "C:\OdooBackups\move-to-server"
)

$ErrorActionPreference = "Stop"

function Read-OdooOptions {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { throw "odoo.conf was not found." }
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
            $opts[$Matches[1].Trim()] = $Matches[2].Trim().Trim('"')
        }
    }
    return $opts
}

function Test-ConfFalse([string]$Value) {
    return [string]::IsNullOrWhiteSpace($Value) -or $Value -in @("False", "false", "None")
}

$opts = Read-OdooOptions -Path $ConfPath
$installRoot = Split-Path -Parent (Split-Path -Parent $ConfPath)
$pgDump = Join-Path $installRoot "PostgreSQL\bin\pg_dump.exe"
$psql = Join-Path $installRoot "PostgreSQL\bin\psql.exe"
if (-not (Test-Path -LiteralPath $pgDump)) { throw "Bundled pg_dump.exe was not found." }

$dbHost = "localhost"
if ($opts.ContainsKey("db_host") -and -not (Test-ConfFalse $opts["db_host"])) { $dbHost = $opts["db_host"] }
$dbPort = "5432"
if ($opts.ContainsKey("db_port") -and -not (Test-ConfFalse $opts["db_port"])) { $dbPort = $opts["db_port"] }
if (-not $opts.ContainsKey("db_user") -or (Test-ConfFalse $opts["db_user"])) { throw "db_user is missing from odoo.conf." }
if (-not $opts.ContainsKey("db_password") -or (Test-ConfFalse $opts["db_password"])) { throw "db_password is missing from odoo.conf. It was not printed." }
if (-not $opts.ContainsKey("data_dir") -or (Test-ConfFalse $opts["data_dir"])) { throw "data_dir is missing from odoo.conf." }

$database = "CateringOps"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$dumpFile = Join-Path $OutDir "database.dump"
$tarFile = Join-Path $OutDir "filestore.tar.gz"
$versionFile = Join-Path $OutDir "postgres_version.txt"

$env:PGPASSWORD = $opts["db_password"]
try {
    $serverVersion = & $psql --host=$dbHost --port=$dbPort --username=$($opts["db_user"]) --dbname=$database --no-password -tAc "SHOW server_version;"
    if ($LASTEXITCODE -ne 0) { throw "Could not read the PostgreSQL version." }
    & $pgDump --host=$dbHost --port=$dbPort --username=$($opts["db_user"]) --format=custom --file=$dumpFile --no-password $database
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed." }
}
finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

if (-not (Test-Path -LiteralPath $dumpFile) -or (Get-Item -LiteralPath $dumpFile).Length -le 0) {
    throw "database.dump is missing or empty."
}

$filestore = Join-Path $opts["data_dir"] "filestore\CateringOps"
if (-not (Test-Path -LiteralPath $filestore)) { throw "Filestore folder was not found. Check data_dir in odoo.conf." }

if (Test-Path -LiteralPath $tarFile) { Remove-Item -LiteralPath $tarFile -Force }
tar -C $filestore -czf $tarFile .
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $tarFile)) { throw "Filestore archive failed. Windows tar is required." }

Set-Content -LiteralPath $versionFile -Value $serverVersion.Trim() -Encoding ASCII
Write-Host "PostgreSQL version: $($serverVersion.Trim())"
Write-Host "Dump: $dumpFile"
Write-Host "Filestore: $tarFile"
Write-Host "Copy these three files to the server. Do not email them."
