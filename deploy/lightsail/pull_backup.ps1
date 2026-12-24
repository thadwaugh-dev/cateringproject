# Pull the newest CateringOps server backup to this PC over SSH.
# Failure is written to the log and the script exits 1.
#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ServerHost,
    [string]$ServerUser = "ubuntu",
    [string]$IdentityFile = "$env:USERPROFILE\.ssh\cateringops_backup",
    [string]$BackupRoot = "C:\OdooBackups\from-server",
    [int]$Keep = 14
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null
$log = Join-Path $BackupRoot "pull.log"

function Write-Log([string]$Message) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -LiteralPath $log -Value $line -Encoding UTF8
    Write-Host $line
}

try {
    Write-Log "Pull started."
    if (-not (Test-Path -LiteralPath $IdentityFile)) { throw "SSH key file was not found." }
    $remote = & ssh -i $IdentityFile -o BatchMode=yes -o StrictHostKeyChecking=accept-new "${ServerUser}@${ServerHost}" "ls -1dt /var/backups/cateringops/CateringOps-* 2>/dev/null | head -n 1"
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($remote)) { throw "Could not list the newest server backup." }
    $remote = $remote.Trim()
    $name = Split-Path -Leaf $remote
    $dest = Join-Path $BackupRoot $name
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    & scp -i $IdentityFile -o BatchMode=yes -r "${ServerUser}@${ServerHost}:${remote}/database.dump" "${ServerUser}@${ServerHost}:${remote}/filestore.tar.gz" $dest
    if ($LASTEXITCODE -ne 0) { throw "scp failed." }
    foreach ($file in @("database.dump", "filestore.tar.gz")) {
        $path = Join-Path $dest $file
        if (-not (Test-Path -LiteralPath $path) -or (Get-Item -LiteralPath $path).Length -le 0) {
            throw "$file is missing or empty after the copy."
        }
    }
    $folders = @(Get-ChildItem -LiteralPath $BackupRoot -Directory | Where-Object { $_.Name -like "CateringOps-*" } | Sort-Object Name)
    if ($folders.Count -gt $Keep) {
        $folders | Select-Object -First ($folders.Count - $Keep) | ForEach-Object {
            Remove-Item -LiteralPath $_.FullName -Recurse -Force
            Write-Log "Removed old copy $($_.Name)"
        }
    }
    Write-Log "Pull finished: $dest"
    exit 0
}
catch {
    Write-Log ("FAILED: {0}" -f $_.Exception.Message)
    exit 1
}
