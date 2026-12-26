# Private Mac and iPhone access

An authorised phone reaches the Mac over a Tailscale network (a tailnet).
[Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) terminates
HTTPS on tailnet TCP 443. It forwards web requests to the loopback address
`127.0.0.1:8050`. SolarLab then requires its own administrator login. The
Mac must be awake, online and running SolarLab. There is no public proxy,
public hostname route, router change or automatic SolarLab startup.

## First time

1. Use your personal identity provider account. Enable a passkey or MFA there,
   protect recovery codes separately and review active sessions. [Tailscale uses
   that provider's MFA](https://tailscale.com/docs/multifactor-auth). MFA protects
   network enrolment. SolarLab still requires its own password.
2. This Mac already has the official application and CLI. On a replacement Mac
   use the [official download](https://tailscale.com/download/mac), review macOS
   network permissions yourself and enable the CLI through the app settings
   if needed. Confirm with `tailscale version` and `tailscale status`. Sign
   into the same personal tailnet on each device. Do not create a second
   tailnet for the phone.
3. Review [Machines](https://login.tailscale.com/admin/machines) for unknown
   devices, sharing, ownership, operating systems and addresses. Remove
   untrusted devices. In the admin console's device management settings
   enable [device approval](https://tailscale.com/docs/features/access-control/device-management/device-approval).
   Review existing devices separately. Install the official Tailscale iOS
   app on the iPhone or iPad, sign in, accept the VPN prompt and approve
   the matching device in Machines. Keep device key expiry enabled.
4. Review the policy below. Verify that only intended devices can reach
   the Mac's HTTPS port. Do not enable SSH, subnet routes, exit nodes,
   port forwarding, public tunnels or Funnel.
5. Create the local administrator in [Authentication](AUTHENTICATION.md).
   Authorise only Serve and HTTPS when prompted. [HTTPS certificate issuance](https://tailscale.com/docs/how-to/set-up-https-certificates)
   can publish the full device DNS name in public certificate transparency
   logs. The certificate does not grant public network access.

## Proposed policy for review only

No ACLs, grants, device approval rules or MFA settings were changed by SolarLab.
In [Access controls](https://login.tailscale.com/admin/acls), copy the original
policy to a secure location before editing. Confirm the Mac and each approved
device by name and address in Machines. This is a fragment for review. Replace
the placeholders with the devices' Tailscale IPv4 addresses and omit any device
you have not approved. Do not paste this over your complete policy.

```json
{
  "grants": [
    {
      "src": ["<iPhone Tailscale IP>", "<iPad Tailscale IP>"],
      "dst": ["<Mac Tailscale IP>"],
      "ip": ["tcp:443"]
    }
  ]
}
```

[Grants are additive](https://tailscale.com/docs/features/access-control/grants/grants-explained).
A permissive existing ACL or grant can still grant other devices access.
Inspect overlapping rules including any default allow-all rule. Model the
effect on unrelated traffic and review changes before narrowing anything.
Use the policy preview and tests to check allowed devices on TCP 443,
denied devices on 443, and no access to 8050. Consider both address families.
Recheck rules after re-enrolment or any address reassignment. Never grant
reachability to the Mac's other ports for this purpose.

## Everyday commands

[Install the launcher and configure the host](INSTALL.md). Run one of the following
commands from the repository root. The launcher selects the existing Conda
environment. You can close Terminal once startup succeeds.

| Command | Purpose |
| --- | --- |
| `./solarlab start` | Run SolarLab and private HTTPS in the background. |
| `./solarlab status` | Print the current listener and private address. |
| `./solarlab stop` | Remove only this mapping before stopping the verified server. |

The launcher also recognises a previous manual `python app.py --tailscale`
launch in this checkout. If you start the app manually, use the same
environment. The commands below are for diagnostics and recovery.

## Manual checks



```bash
cd ~/Documents/residential-energy-platform
conda activate residential_solar_platform
lsof -nP -iTCP:8050 -sTCP:LISTEN
tailscale status
tailscale serve status --json
tailscale serve status
tailscale funnel status
```

A background Serve mapping persists independently of SolarLab. If it already
points only to SolarLab, reuse it. Only when the mapping is absent and 443
is free, enable it with the guarded helper.

```bash
python scripts/tailnet.py enable
```

The helper checks for other mappings, visible listeners, SolarLab's HTTPS
login cookie and a protected layout. It invokes the installed [Serve CLI](https://tailscale.com/docs/reference/tailscale-cli/serve)
with `--bg --https=443 http://127.0.0.1:8050`. If prompted, review the
Serve-only authorisation on the Mac. If another service uses 443, stop.
Never reset the tailnet configuration. The HTTPS URL printed by
`tailscale serve status` is the address to bookmark. The only acceptable
exposure label is **tailnet only**. Funnel status may list that same
private mapping. The JSON must show no enabled AllowFunnel entry.

## Stop, recover or revert

Normally use `./solarlab stop`. If manual recovery is necessary, use this order.

1. Disable the mapping **before** releasing port 8050. Otherwise a different
   app that subsequently takes the port could be forwarded by Serve.
   The helper refuses to change anything if the mapping differs from this
   one SolarLab proxy.

   ```bash
   python scripts/tailnet.py disable
   tailscale serve status --json
   tailscale funnel status
   ```

2. Press Control-C in the app Terminal. For a detached instance, use
   `lsof -nP -iTCP:8050 -sTCP:LISTEN`, check `ps -p PID -o command=` and
   `lsof -a -p PID -d cwd` against this project. Only after confirming the
   exact SolarLab process, run `kill -INT PID` with its numeric ID.
   Verify that the listener disappeared.
3. The initial Serve configuration was empty. Removing only this mapping
   restores that configuration. To continue on this Mac alone, run
   `python app.py`. Keep both the loopback binding and authentication.
   If rolling back application code, keep Serve off and inspect the binding
   first. Do not launch a legacy all-interface server. Changes you make
   separately in the admin console must be reviewed and reversed there.
4. If the endpoint fails, check Mac sleep, CLI status, device approval, policy,
   the exact HTTPS name, Serve status and the local login. First certificate
   issuance may take time. Never bypass browser certificate warnings.
   A 400 for the private host often means the app was started without
   `--tailscale` or the Mac was renamed. Check DNS and restart safely.

## iPhone acceptance test

Use cellular data with Wi-Fi disabled. Use a **new private Safari session**
and load the full HTTPS address afresh each time. A previously rendered
tab is not a connectivity test.

1. Disconnect Tailscale. A fresh connection must fail. If it loads, stop
   using the endpoint, disable the mapping and inspect the network.
2. Connect Tailscale. Before signing in, Overview and Saved Scenarios must
   lead to login. Opening `/_dash-layout` must return an error without data.
3. Sign in with the administrator you created. Check the sidebar, upload
   a small non-private CSV, run a known scenario and download a report.
   Sign out. Reopening a protected URL must require a fresh login.
4. Test an unapproved device separately. Network restrictions should prevent
   even the login page from loading. A successful test from one phone cannot
   demonstrate that other devices are denied.

## Lost device

[Remove the device](https://tailscale.com/docs/features/access-control/device-management/how-to/remove)
from Machines immediately. Remove its grant, revoke identity-provider sessions,
review approved devices, reset the SolarLab password and use the device's
remote-lock or wipe facility. Disable Serve during investigation if necessary.
Revocation cannot erase downloaded files or browser-local copies.
