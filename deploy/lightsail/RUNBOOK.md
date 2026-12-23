# CateringOps on Lightsail

This is the hosted server. The monthly cost of the plan below is **$12**. Do not add Lightsail snapshots, a managed database, a load balancer, or paid backup storage unless you decide to pay for them separately. Those are optional and are not part of this setup.

Ubuntu **24.04 LTS**. Odoo 18’s official package page says the deb supports Ubuntu 22.04 LTS **or newer**. 24.04 is the current LTS, and 22.04 standard support ends in April 2027, so a new server should start on 24.04.

You will need a domain name. This runbook uses `catering.example.com` as a stand-in. Replace it with the real name. Do not put the real name, passwords, or Stripe keys in git or in chat.

Only Thad does the steps marked **Thad only**.

## 1. Billing alert — Thad only, no extra cost

The AWS account is on the Paid plan. Set a spending alert before the server runs for a month.

AWS Budgets that only send email are free. Do not add a budget action, and do not turn on a Budget Report. Those are the parts that can cost money.

1. Open Billing and Cost Management → Budgets → Create budget.
2. Choose a cost budget. Period: monthly. Amount: `20` dollars. That is above the $12 plan, so a surprise add-on shows up, and normal use does not.
3. Alert when actual spend is greater than 80% of the budget, and again when forecasted spend is greater than 100%.
4. Email the alert to Thad only.
5. Do not attach an action. Save the budget.

You should see the budget listed with no action on it.

## 2. Create the instance — Thad only

1. Sign in to the Lightsail console.
2. Create instance.
3. Region: the one closest to the restaurants. Platform: Linux/Unix. Blueprint: OS Only, **Ubuntu 24.04 LTS**.
4. Plan: **$12 / month**, 2 GB RAM, 2 vCPU, 60 GB SSD.
5. Name it `cateringops`.
6. Create the instance. Wait until it says Running.

You should see a public IP on the instance page. That address can change if the instance is deleted. The next step pins it.

## 3. Attach a static IP — Thad only

1. Lightsail → Networking → Create static IP.
2. Attach it to `cateringops`.
3. Write the static IP down. A static IP is free while it is attached to a running instance.

## 4. Firewall — Thad only

On the instance → Networking → IPv4 Firewall. Leave exactly:

| Application | Port | Source |
| --- | --- | --- |
| SSH | 22 | Your current public IP, if Lightsail lets you restrict it. Otherwise Anywhere, because login is key-only. |
| HTTP | 80 | Anywhere. Caddy uses this to issue the certificate and to redirect to HTTPS. |
| HTTPS | 443 | Anywhere. |

Do not open 8069, 8072, or 5432. Odoo and PostgreSQL stay on the server itself.

The setup script also turns on the Ubuntu firewall. It allows SSH first, then turns the firewall on, so the setup session is not locked out.

## 5. DNS — Thad only

At the company that holds the domain, add an **A** record:

- Name: the host you chose, for example `catering`
- Value: the static IP
- TTL: 300 seconds is fine

Wait until this, run on your PC, prints the static IP:

```powershell
Resolve-DnsName catering.example.com
```

## 6. Connect

Lightsail → the instance → Connect using SSH. Or, from PowerShell, using the key Lightsail gave you:

```powershell
ssh -i $env:USERPROFILE\Downloads\LightsailDefaultKey.pem ubuntu@STATIC_IP
```

You should see an `ubuntu@` prompt.

## 7. Run the setup script

On the server:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone --branch cursor/customer-venue-crm-e690 https://github.com/thadwaugh-dev/cateringproject.git /tmp/cateringproject
sudo bash /tmp/cateringproject/deploy/lightsail/setup.sh --domain catering.example.com
```

This takes several minutes. It installs PostgreSQL, Odoo 18 Community from the official nightly package, wkhtmltopdf 0.12.6 with patched Qt, Caddy, swap, and the backup timer. Running it again is safe. It keeps a Stripe key you already typed.

`--skip-firewall` is for a test machine only. It leaves the Ubuntu firewall off. Do not use it on the real server.

You should see `Setup finished.` and `Odoo is off until the import.`

The real server does not install a blank database. Setup leaves Odoo stopped and disabled until the import. Starting Odoo with `db_name = CateringOps` and no such database creates a blank database whose default login is admin/admin. Do not start Odoo by hand before the import.

If this server already ran an older setup and Odoo created that blank database, stop Odoo, then update only the code before the import:

```bash
sudo systemctl stop odoo
sudo git -C /opt/cateringproject fetch origin cursor/customer-venue-crm-e690
sudo git -C /opt/cateringproject checkout cursor/customer-venue-crm-e690
sudo git -C /opt/cateringproject pull --ff-only origin cursor/customer-venue-crm-e690
```

That updates the files only. It does not start Odoo. Then run the import in step 9. The import replaces a blank auto-created CateringOps database if one is still there.

A fresh install of `catering_ops` is only for a scratch test. If you ever need one:

```bash
sudo bash /opt/cateringproject/deploy/lightsail/install_module.sh
```

That command stops Odoo, installs the module with no demo data, replaces the default admin password, and starts Odoo again. The new admin password is only in `/root/cateringops-admin-password` on the server.

The master password is only in `/root/cateringops-master-password` on the server. Do not paste it into chat.

## 8. Stripe key — Thad only

On the server:

```bash
sudo nano /etc/odoo/odoo.conf
```

Find the line that starts with `catering_stripe_secret_key_fayetteville`. Type the live restricted key after the equals sign. Save. Then, only after the import has started Odoo:

```bash
sudo systemctl restart odoo
```

Do not put that key in git, email, or a text message. A Little Rock order does not use this key.

## 9. Move the database from the Windows PC

The workbench build is Odoo 18.0.20260830. Odoo’s Windows installer used PostgreSQL 12 until May 2026 and PostgreSQL 16 after that. This server uses Ubuntu 24.04’s PostgreSQL 16. A dump from 12 or 16 can be restored onto 16. A dump from a newer PostgreSQL cannot be restored onto an older one. The import script checks the version file and stops if the dump is newer.

On the PC, print the version before the move:

```powershell
& "C:\Program Files\Odoo 18.0.20260830\PostgreSQL\bin\psql.exe" --version
```

Stop taking orders on the PC before the dump. An order saved on the PC after the dump will not be on the server.

On the PC, Administrator PowerShell, with Odoo still running so PostgreSQL is up:

```powershell
cd C:\Users\pcuser\Documents\CateringProject
git pull
powershell -NoProfile -ExecutionPolicy Bypass -File .\deploy\lightsail\export_workbench.ps1
```

You should see the PostgreSQL version and the paths of `database.dump` and `filestore.tar.gz` under `C:\OdooBackups\move-to-server`.

Copy the three files to the server:

```powershell
scp -i $env:USERPROFILE\Downloads\LightsailDefaultKey.pem C:\OdooBackups\move-to-server\database.dump C:\OdooBackups\move-to-server\filestore.tar.gz C:\OdooBackups\move-to-server\postgres_version.txt ubuntu@STATIC_IP:/tmp/
```

On the server:

```bash
sudo mkdir -p /tmp/cateringops-move
sudo mv /tmp/database.dump /tmp/filestore.tar.gz /tmp/postgres_version.txt /tmp/cateringops-move/
sudo BASE_URL=https://catering.example.com bash /opt/cateringproject/deploy/lightsail/import_database.sh /tmp/cateringops-move
```

You should see the version check pass, then counts for partners, venues, orders, and saved cards. Write those counts down and compare them with the PC. A successful import enables Odoo and starts it. A failed import leaves Odoo stopped.

Then remove test-mode saved cards. Test `cus_` and `pm_` ids belong to the Stripe test account. The live key cannot charge them. If they stay, Charge tries the saved test card, Stripe rejects it, and the order is marked failed instead of opening the card page. This step deletes those saved-card rows only. Paid payment history stays. The next live charge asks for the card again.

```bash
sudo bash /opt/cateringproject/deploy/lightsail/clear_test_cards.sh
```

You should see saved card rows after: 0.

Then preview the Fayetteville company details, sales tax, and products. The preview changes nothing:

```bash
sudo bash /opt/cateringproject/deploy/lightsail/load_fayetteville.sh
```

If the preview looks right, apply it:

```bash
sudo bash /opt/cateringproject/deploy/lightsail/load_fayetteville.sh --apply
```

A second run updates the same Fayetteville records. It does not create duplicates, and it does not overwrite a price that was changed online unless you also pass `--force-prices`. Little Rock records are left alone.

Copy the private client folder to the server. Do not put those CSV files in git. Preview first, then apply:

```bash
sudo bash /opt/cateringproject/deploy/lightsail/load_fayetteville_clients.sh /path/to/folder
sudo bash /opt/cateringproject/deploy/lightsail/load_fayetteville_clients.sh /path/to/folder --apply
```

The preview writes nothing. Apply takes a backup, then loads Fayetteville businesses, clients, venues, and rep-clinic links. A second apply keeps website edits and extra links. Little Rock records are left alone. The output shows counts and loader keys only.

Open `https://catering.example.com` and log in. Open one old quotation and confirm the Food Sheet still computes.

**Cutover.** After that check, the Windows Odoo is not used for real orders. Do not Charge or save new orders there. New orders happen only on the https site. The PC’s job after cutover is to download the nightly server backup.

## 10. Checks

- `https://catering.example.com` shows the login page. `http://` redirects to `https://`.
- `https://catering.example.com/web/database/manager` returns 404. The same block covers `/web/database/selector` and the other `/web/database` paths.
- A BYOP order computes a Food Sheet and a Driver Pull Sheet, and Print produces a PDF with the company header.
- Three users can log in: Thad, Michelle, and the Fayetteville manager. Each user has only the companies they should see.

## 11. Nightly backup, and a copy on the PC

The server writes `/var/backups/cateringops` every night at 2:15 AM Chicago time and keeps 14 days. Log: `/var/backups/cateringops/backup.log`. The backup is readable by the `ubuntu` user and not by other users.

On the PC, create a key used only for backups:

```powershell
ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\cateringops_backup -N '""'
```

Copy the public key to the server and add it to `ubuntu`’s authorized keys.

Test the pull:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\pcuser\Documents\CateringProject\deploy\lightsail\pull_backup.ps1 -ServerHost STATIC_IP
```

You should see `Pull finished` and a new folder under `C:\OdooBackups\from-server`. If it fails, the same line is in `C:\OdooBackups\from-server\pull.log` and the script exits with an error.

Schedule it for 3:00 AM, after the server backup:

```powershell
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-NoProfile -ExecutionPolicy Bypass -File "C:\Users\pcuser\Documents\CateringProject\deploy\lightsail\pull_backup.ps1" -ServerHost STATIC_IP'
$trigger = New-ScheduledTaskTrigger -Daily -At 3:00AM
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName "CateringOps pull server backup" -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force
```

SYSTEM must be able to read the SSH key. If the task fails, run the pull once while logged in and read `pull.log`.

## 12. Update catering_ops

On the server, one command. It backs up first, pulls the branch, and upgrades the module.

```bash
sudo bash /opt/cateringproject/deploy/lightsail/update.sh
```

You should see `Upgrade finished.` If the upgrade fails, the script puts the previous code and the backup from before the update back, then starts Odoo.

### Rollback

If you need to roll back by hand after a finished update:

1. Note the backup folder printed by the update, or the newest folder in `/var/backups/cateringops`.
2. Put the code back: `sudo git -C /opt/cateringproject reset --hard PREVIOUS_COMMIT`
3. Restore that backup:

```bash
sudo bash /opt/cateringproject/deploy/lightsail/restore.sh /var/backups/cateringops/CateringOps-YYYY-MM-DD_HHMMSS
```

4. Log in and open the quotation you checked before the update.

## 13. Restore the copy on the PC

This replaces the server database. Do it only when you mean to.

Copy the PC folder back to the server, then run `restore.sh` on that folder the same way as the rollback step.

## If the repo is made private

The setup script clones `https://github.com/thadwaugh-dev/cateringproject.git`. A private repo will refuse that clone until the server has read access. Add a read-only deploy key on the server and clone with that key. Do not put a personal access token in the script or in git.

## Optional costs, not included

- A new domain name, if you do not already own one. The $12 plan does not include a domain.
- Lightsail automatic snapshots: extra monthly fee.
- Lightsail managed database: extra monthly fee. This setup uses PostgreSQL on the same instance.
- A load balancer: extra monthly fee. Three users do not need one.
- Object storage for backups: extra. The 14-day copy on the PC is the off-server backup.
- An AWS Budget Report email: $0.01 per report. The budget alert in step 1 does not use a report.
