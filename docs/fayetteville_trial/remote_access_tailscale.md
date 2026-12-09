# Remote access for the Fayetteville trial

The workbench stays on the office PC. The Fayetteville manager and Michelle reach Odoo in a browser over Tailscale, at an `https://….ts.net` address. Tailscale Serve presents HTTPS on port 443 and forwards it to Odoo on this PC at `http://127.0.0.1:8069`.

Do not turn on Tailscale Funnel. Funnel publishes the PC to the public internet. This trial stays inside your tailnet.

Commands below match Tailscale’s current Serve CLI (`tailscale serve`, `--bg`, `--https`). Serve syntax changed in Tailscale 1.52. If `tailscale serve --help` does not show `--bg`, update Tailscale, then run the command again. Docs used: [tailscale serve](https://tailscale.com/docs/reference/tailscale-cli/serve) and [Serve examples](https://tailscale.com/docs/reference/examples/serve), checked December 2026.

Stripe’s card page is on Stripe’s own HTTPS site. Odoo still has to be opened over HTTPS, because the return from Stripe uses `web.base.url` and the browser session has to survive the proxy.

## 1. Install Tailscale on the workbench

Download the Windows installer from https://tailscale.com/download/windows and run it. When it finishes, the Tailscale icon sits in the system tray.

Sign in with the tailnet owner account (the account that can open https://login.tailscale.com/admin). Approve the device if the admin page asks.

## 2. Turn on MagicDNS and HTTPS certificates

In a browser, open https://login.tailscale.com/admin/dns.

1. Enable MagicDNS.
2. On the same DNS page, enable HTTPS Certificates.

Serve will also print a login URL if HTTPS is still off. Open that URL, approve certificates, then run the serve command again.

Write down the machine’s name from the Machines page. It looks like `workbench-name.tailnet-name.ts.net`. That full name is the Odoo address. No secret belongs in that name.

## 3. Keep the PC awake

The trial this afternoon needs the PC on. Sleep will drop the manager’s session.

Open an **Administrator** PowerShell (Start, type PowerShell, right-click, Run as administrator).

```powershell
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 20
```

`0` means “never” for sleep and hibernate while plugged in. The monitor can still turn off.

Also open Settings → System → Power → Screen and sleep, and set “When plugged in, put my device to sleep” to Never.

Leave the lid open if this is a laptop. A closed lid often sleeps even when the timeout is never.

## 4. Tell Odoo it is behind HTTPS

Odoo is still listening on port 8069. Tailscale is the HTTPS front door. Two settings make Odoo generate https links.

### 4a. proxy_mode in odoo.conf

Edit `C:\Program Files\Odoo 18.0.20260830\server\odoo.conf` as Administrator. Under `[options]` add or set this line. Do not change the Stripe key lines while you are in the file, and do not copy those lines anywhere.

```text
proxy_mode = True
```

Save the file.

### 4b. Restart Odoo

Administrator PowerShell:

```powershell
Restart-Service odoo-server-18.0
```

Wait until the service status is Running. Local check, still on this PC:

```powershell
Invoke-WebRequest -Uri http://127.0.0.1:8069/web/login -UseBasicParsing | Select-Object StatusCode
```

You want status 200.

### 4c. Freeze the public address

In Odoo, turn on developer mode: Settings → General Settings → Developer Tools → Activate the developer mode.

Then Settings → Technical → Parameters → System Parameters.

Set these two parameters. Use the real `ts.net` name from the Machines page. Do not add a port.

| Key | Value |
| --- | --- |
| `web.base.url` | `https://workbench-name.tailnet-name.ts.net` |
| `web.base.url.freeze` | `True` |

Create each parameter if it is not already there. `web.base.url.freeze` set to True stops Odoo from rewriting the address back to `http://127.0.0.1:8069` on the next request.

## 5. Start the HTTPS proxy

Administrator PowerShell. This listens on 443 and forwards to Odoo. `--bg` stores the config in Tailscale and brings it back after a reboot or after `tailscale down` / `tailscale up`. Closing the window does not stop it.

```powershell
tailscale serve --bg --https=443 http://127.0.0.1:8069
```

Tailscale prints a line like:

```text
https://workbench-name.tailnet-name.ts.net
|-- / proxy http://127.0.0.1:8069
```

Check it:

```powershell
tailscale serve status
```

On this PC, open `https://workbench-name.tailnet-name.ts.net/web/login` in a browser. The certificate should be valid, and the Odoo login page should load.

To turn the proxy off later (do not do this during the trial):

```powershell
tailscale serve --https=443 off
```

## 6. Invite the manager and Michelle, and limit them to port 443

Give them a tailnet invite. Do not give them a Windows login on the workbench, and do not give them Thad’s Odoo login.

1. Admin console → Users → Invite users. Send the invite to the manager and to Michelle.
2. Admin console → Access controls. The default policy on a new tailnet allows every user to reach every device on every port. A new grant does **not** remove that. If an allow-all rule is still there, delete it or the port limit does nothing.
3. Add a group that contains only those two people, a tag for this PC, and one grant for TCP 443.

In the policy file that looks like this. Replace the emails. Leave every other user’s access out.

```json
{
  "groups": {
    "group:catering-trial": [
      "manager@example.com",
      "michelle@example.com"
    ]
  },
  "tagOwners": {
    "tag:catering-workbench": []
  },
  "grants": [
    {
      "src": ["group:catering-trial"],
      "dst": ["tag:catering-workbench"],
      "ip": ["tcp:443"]
    }
  ]
}
```

An empty `tagOwners` list means only Owners, Admins, and Network admins can put that tag on a device. The manager cannot tag other machines.

Tag this PC. Administrator PowerShell:

```powershell
tailscale up --advertise-tags=tag:catering-workbench
```

If the admin console asks you to approve the tag, approve `tag:catering-workbench` on the Machines page. Then run `tailscale serve status` again and confirm the HTTPS proxy is still listed. Tagging re-authenticates the machine; `--bg` serve is supposed to come back, and this check proves it did.

Thad’s own devices still need a way in. Add Thad’s user to a grant for this tag, or keep an owner device rule that you write down in the policy. Do not leave an allow-all rule in place and assume the 443 grant is the only access.

What this does not open: file shares, Remote Desktop, port 8069 on the tailnet, or a public website. Odoo on 8069 stays on localhost. Only the Tailscale HTTPS proxy is reachable, and only by the people in the grant.

## 7. On the manager’s and Michelle’s devices

They install Tailscale, sign in with the invited account, and open the `https://….ts.net/web/login` address. They bookmark that address. They need their own Odoo user as well (see the trial README). Tailscale only carries the browser to the login page.

### Windows

1. Install from https://tailscale.com/download/windows.
2. Sign in with the invited email.
3. When the tray icon says Connected, open Edge or Chrome to `https://workbench-name.tailnet-name.ts.net/web/login`.
4. Bookmark that page.

### Mac

1. Install from https://tailscale.com/download/macos, or the App Store.
2. Sign in with the invited email. Allow the VPN configuration when macOS asks.
3. Open Safari or Chrome to the same `https://….ts.net/web/login` address.
4. Bookmark it.

### iPhone

1. Install Tailscale from the App Store.
2. Sign in with the invited email. Allow the VPN configuration.
3. Open Safari to `https://workbench-name.tailnet-name.ts.net/web/login`.
4. Share → Add to Home Screen.

### Android

1. Install Tailscale from the Play Store.
2. Sign in with the invited email. Allow the VPN connection.
3. Open Chrome to the same address.
4. Chrome menu → Add to Home screen.

The phone and the laptop must show Connected in Tailscale before the address will resolve.

## Troubleshooting

**The ts.net address does not load.** On the workbench, `tailscale serve status` should show port 443 proxying to `127.0.0.1:8069`. Then `tailscale status` should show this PC and the other device as active. On the other device, Tailscale must say Connected.

**Certificate warning, or the browser says the name does not match.** HTTPS Certificates must be enabled, and the address must be the MagicDNS name, not the 100.x address and not `http://`.

**Odoo sends you back to http://127.0.0.1:8069 or http://localhost:8069.** `proxy_mode = True` is missing or the service was not restarted. `web.base.url` must be the https ts.net address, and `web.base.url.freeze` must be True.

**Login works on the PC and fails from the phone.** The phone is not on the tailnet, or the grant does not include that user, or an old bookmark uses `http://`.

**The page loads and then Odoo says the database manager.** You opened port 8069 directly, or the Host header is wrong. Use the https address from `tailscale serve status`, not `:8069`.

**Serve disappeared after a reboot.** The command needs `--bg`. Run `tailscale serve status`. If the proxy is missing, run the serve command from step 5 again. Also confirm the Tailscale Windows service is running:

```powershell
Get-Service Tailscale
```

**Sleep.** If the manager’s browser spins, the PC slept. Repeat the `powercfg` commands in step 3 and confirm the power setting is Never while plugged in.

**Do not paste** the Stripe key, the database password, or `odoo.conf` into chat, email, or a Tailscale ACL.
