# Fayetteville trial — this afternoon

The manager takes one real Fayetteville order, prints the Food Sheet and the Driver Pull Sheet, and the card is charged with the Fayetteville Stripe key. Thad runs every step on the Windows workbench. PR #1 stays open.

Company switcher on **Fayetteville** for the order, the products, and the tax. Little Rock orders keep using the Little Rock Stripe key. The charge looks up `catering_stripe_secret_key_` plus the company name. A Fayetteville key is never used for a Little Rock order, and there is no fallback to the other company’s key.

Food quantities are already shared. Packages have no company field. See below. Do not copy rules.

## 1. Confirm 18.0.1.9.0 and S00023

Apps → Catering Ops should already show **18.0.1.9.0**. Open S00023 (Little Rock, Build Your Own Pita Bar, 50 guests, chicken 30, gyro 20, hummus for 30, split pita, baklava 30, sweet tea 2, unsweet tea 2, needs ice on). Compute Prep Sheet. Expect:

- Toppings: lettuce 50 handfuls, tomato 100 slices, onion 150 rings
- Cut pita 7.5 grilled and 7.5 fried, whole pita 50
- Baklava 30, dessert plates 30
- Driver: cups 40, ice 4, sweeteners 2, tongs 7, small spoons 3, no medium spoon

If those numbers are wrong, stop and upgrade 18.0.1.9.0 before the trial. The steps are at the bottom of this file.

## 2. Pull this update

This commit does not change food math and does not change the module version. Upgrade stays on 18.0.1.9.0. Pull anyway so the workbench has the docs and `scripts/backup_odoo.ps1`.

Administrator PowerShell:

```powershell
cd C:\Users\pcuser\Documents\CateringProject
git pull
Restart-Service odoo-server-18.0
```

Then Apps → Catering Ops → Upgrade. The version line stays **18.0.1.9.0**.

## 3. Prices and tax

Follow [prices_and_tax.md](prices_and_tax.md). The Catering tab does not price the package, desserts, tea, extras, delivery, or tip. The Charge button charges the Order Lines total, tax included. Create the Fayetteville tax and the products while the company switcher says Fayetteville. The repo does not contain dollar amounts or the Little Rock tax rate.

## 4. Tailscale

Follow [remote_access_tailscale.md](remote_access_tailscale.md). HTTPS on the tailnet, proxy to `127.0.0.1:8069`, `proxy_mode = True`, `web.base.url` frozen to the `https://….ts.net` address. Invite the manager and Michelle to the tailnet. Do not give them a Windows login. Limit them to TCP 443 on this PC, and remove any allow-all rule or the limit does nothing.

## 5. Odoo logins

Create two Odoo users (Settings → Users). Give each Sales: User, and **only** the Fayetteville company in Allowed Companies. Do not add Little Rock. Do not share `thad@mylittlegreek.com`.

They sign into Tailscale with the invite, open the https address, and sign into Odoo with the user you just created.

## 6. Live Stripe key

Thad edits `C:\Program Files\Odoo 18.0.20260830\server\odoo.conf` on the PC. Under `[options]`:

```text
catering_stripe_secret_key_fayetteville = rk_live_...
```

Paste the Fayetteville restricted live key only into that file. Do not put it in chat, in this repo, in an email, or in the Odoo database. Restart the service after the edit:

```powershell
Restart-Service odoo-server-18.0
```

In the Stripe dashboard, switch that account to live mode. Leave the card form as cards only (the Checkout session already requests `card`). Turn off other payment methods on the live account if the dashboard still offers them.

Proof charge: a Fayetteville quotation with a single $1 order line, Charge, pay with a real card, then refund that payment in the Stripe dashboard. Confirm the payment row shows the Fayetteville company. A Little Rock order must not be charged in this test.

## 7. Backup

Follow [nightly_backup.md](nightly_backup.md). Run `scripts/backup_odoo.ps1` once by hand and check the dump and the zip. Then register the 2:00 AM task. Do this before the live card charge so a bad click can be restored.

## 8. Dry run, then the real order

Still on Fayetteville:

1. New quotation. Customer and venue belong to Fayetteville. Package, guest count, protein counts that add up to the guest count.
2. Order Lines: package quantity and unit price, plus any dessert, tea, extra, or delivery line you intend to charge. Taxes column shows the Fayetteville tax.
3. Catering tab: dessert and tea quantities, extras for the kitchen. Compute Prep Sheet.
4. Open Food Sheet and Open Driver Pull Sheet. Print each from the browser.
5. Confirm the totals, then Charge.

For the $1 proof, use a one-line order first. The real order uses the prices from step 3.
