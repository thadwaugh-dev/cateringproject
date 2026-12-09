# Nightly CateringOps backup

`scripts/backup_odoo.ps1` writes a full backup of the CateringOps database and its filestore. It reads `db_host`, `db_port`, `db_user`, `db_password`, `db_name`, and `data_dir` from `odoo.conf`. It never prints the database password or the Stripe key. The password is passed to `pg_dump` through the process environment and cleared before the script exits.

Default folder: `C:\OdooBackups`. Each run creates `CateringOps-yyyy-MM-dd_HHmmss` with `database.dump` (pg_dump custom format) and `filestore.zip`. The log is `C:\OdooBackups\backup.log`. After a good run the script keeps the newest 14 folders and deletes older `CateringOps-*` folders in that root. A failed run exits with code 1.

Backups do not belong in git. `C:\OdooBackups` is outside the repo. If a backup is ever placed inside the repo, `/OdooBackups/` is gitignored.

## 1. First manual run

Open **Administrator** PowerShell.

```powershell
cd C:\Users\pcuser\Documents\CateringProject
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\backup_odoo.ps1
```

Wait until the window prints `Backup finished.` The exit code should be 0:

```powershell
$LASTEXITCODE
```

If it prints `FAILED`, read the last lines of the log. The script names a missing `data_dir`, a missing filestore, or a missing `pg_dump.exe` without quoting secrets.

```powershell
Get-Content C:\OdooBackups\backup.log -Tail 30
```

`pg_dump.exe` is expected at `C:\Program Files\Odoo 18.0.20260830\PostgreSQL\bin\pg_dump.exe`, next to the `server` folder that holds `odoo.conf`. If the installer put PostgreSQL somewhere else, the script also checks `PATH`.

## 2. Check the backup

```powershell
Get-ChildItem C:\OdooBackups\CateringOps-* | Sort-Object Name | Select-Object -Last 1 | Get-ChildItem
```

You want `database.dump` and `filestore.zip`, both larger than 0 bytes. Open `backup.log` and confirm the newest lines are `Backup finished.` and there is no `FAILED` on that run.

Do not email the dump. It contains the database, including customers.

## 3. Register the 2:00 AM task

The task runs as SYSTEM, so it runs whether or not anyone is logged in, and it does not store a Windows password. SYSTEM can read the Odoo config and the filestore. `-WakeToRun` asks Windows to wake the PC. The PC must be plugged in, and wake timers must be allowed.

Administrator PowerShell, once:

```powershell
powercfg /setacvalueindex SCHEME_CURRENT SUB_SLEEP RTCWAKE 1
powercfg /setactive SCHEME_CURRENT
```

Register the task:

```powershell
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-NoProfile -ExecutionPolicy Bypass -File "C:\Users\pcuser\Documents\CateringProject\scripts\backup_odoo.ps1"'
$trigger = New-ScheduledTaskTrigger -Daily -At 2:00AM
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName "Odoo CateringOps nightly backup" -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force
```

Run it once from Task Scheduler’s “Run” or from PowerShell, then check the exit code and the log:

```powershell
Start-ScheduledTask -TaskName "Odoo CateringOps nightly backup"
Start-Sleep -Seconds 20
Get-ScheduledTaskInfo -TaskName "Odoo CateringOps nightly backup" | Select-Object LastTaskResult, LastRunTime
Get-Content C:\OdooBackups\backup.log -Tail 15
```

`LastTaskResult` of `0` means the script exited 0. Anything else means it failed. Read `backup.log`.

The task does not replace the “keep the PC awake” setting used for the afternoon trial. At night the PC may sleep. `-WakeToRun` plus the wake-timer command above is what brings it up at 2:00 AM. If the office PC is unplugged, it will not wake.

## 4. Restore

Practice on a copy before you restore over CateringOps. Stop Odoo first so nothing writes during the restore.

Administrator PowerShell:

```powershell
Stop-Service odoo-server-18.0
```

The next command asks for the database password in the window. It is not saved and it is not written into a file. Replace the folder name with the backup you checked.

```powershell
$env:PGPASSWORD = Read-Host "PostgreSQL password"
& "C:\Program Files\Odoo 18.0.20260830\PostgreSQL\bin\pg_restore.exe" --host=localhost --port=5432 --username=odoo --dbname=CateringOps --clean --if-exists --no-owner --no-password "C:\OdooBackups\CateringOps-YYYY-MM-DD_HHMMSS\database.dump"
Remove-Item Env:PGPASSWORD
```

Use the `db_user` and `db_port` from `odoo.conf` if they are not `odoo` and `5432`. Do not put the password in the command line.

`--clean` drops existing objects in CateringOps before recreating them. Point `--dbname` at a new empty database if you want to look without overwriting.

Unpack the filestore over the `data_dir` from `odoo.conf` (the `filestore\CateringOps` folder). Move the current filestore aside first.

```powershell
$dataDir = "PASTE data_dir FROM odoo.conf"
Rename-Item -LiteralPath "$dataDir\filestore\CateringOps" -NewName "CateringOps.before-restore"
New-Item -ItemType Directory -Force -Path "$dataDir\filestore\CateringOps" | Out-Null
Expand-Archive -LiteralPath "C:\OdooBackups\CateringOps-YYYY-MM-DD_HHMMSS\filestore.zip" -DestinationPath "$dataDir\filestore\CateringOps"
```

Start Odoo:

```powershell
Start-Service odoo-server-18.0
```

Log in and open a quotation you know was in that backup. If the restore is wrong, stop the service, rename the `.before-restore` folder back, and restore a different dump.
