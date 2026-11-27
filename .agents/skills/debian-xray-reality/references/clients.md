# Clash Mi profiles and connection checks

## Export the same profile for any device

Run these commands on your computer from the repository root. Use your own SSH account, public endpoint, and external SSH port in place of the examples. The URI is an access credential. Store it and its YAML in a folder accessible only to your account. The repository ignores `secrets/`.

### macOS and Linux terminal

Run `python3 --version` to check for Python 3.11 or newer.

```bash
umask 077
mkdir -p secrets
(
  set -C
  ssh -T -p 2222 root@203.0.113.10 'cat /etc/xray-reality/client.uri' > secrets/vps.uri
) &&
  python3 .agents/skills/debian-xray-reality/scripts/clash_profile.py \
    --input secrets/vps.uri --output secrets/vps.yaml
```

### Windows PowerShell

Check for `ssh.exe`, `scp.exe`, and Python 3.11 or newer. Enable the Windows OpenSSH **Client** feature if needed. Substitute `python` for `py -3` if Python was installed without the launcher. [Microsoft OpenSSH documentation](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse)

```powershell
New-Item -ItemType Directory -Path .\secrets -Force | Out-Null
if (Test-Path -LiteralPath .\secrets\vps.uri) { throw 'Choose a new URI filename.' }
scp.exe -P 2222 root@203.0.113.10:/etc/xray-reality/client.uri .\secrets\vps.uri
if ($LASTEXITCODE -ne 0) { throw 'SSH export failed.' }
py -3 .\.agents\skills\debian-xray-reality\scripts\clash_profile.py --input .\secrets\vps.uri --output .\secrets\vps.yaml
```

SCP preserves the URI bytes. The converter also accepts UTF-8 with or without a BOM and UTF-16 with a BOM, such as a Windows PowerShell text export. It writes UTF-8 YAML and refuses to replace an existing profile. On macOS/Linux the generated YAML has mode `0600`. On Windows, access follows the destination folder's Windows ACLs. [PowerShell text encoding](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_character_encoding)

On a non-root SSH account, read the server URI via authorized sudo in a trusted terminal. Keep the exported contents in a private file and run the same converter.

## Install and import

Choose the [official Clash Mi release](https://clashmi.app/download) for your device.

| Platform | Setup |
| --- | --- |
| **Windows** | Use the official x64 installer or extract the portable ZIP before launching it. For TUN, relaunch Clash Mi as administrator and enable **Core Settings → TUN → Override** and **Enable** when using this generated YAML. The system proxy mode serves apps that honor it. [Windows TUN FAQ](https://clashmi.app/guide/faq) |
| **macOS** | Use the official macOS package and approve the VPN configuration prompt if shown. Use the default route first. If it conflicts with an existing VPN, check the selected interface before creating a machine-specific profile. [macOS guide](https://clashmi.app/guide/macos) |
| **Linux desktop** | Select the official amd64 `.deb` (Debian/Ubuntu), `.rpm` (Fedora/RHEL), or AppImage. The Linux guide covers package installation and platform requirements. For TUN, follow the app and system permission prompts. For an app-specific or headless route, use the loopback proxy below. [Linux guide](https://clashmi.app/guide/linux) |
| **iOS / Android** | Transfer the YAML to the device privately, such as with AirDrop to Files on iOS or a USB file transfer on Android. Use the official app and approve the normal VPN prompt. |

1. In Clash Mi, open **My Configurations → ＋ → Import Configuration File** (**我的配置 → ＋ → 导入配置文件**) and choose the generated YAML. Select that profile, choose the **VPS** policy group and **Rule** mode, then connect. [Clash Mi user guide](https://clashmi.app/guide/)
2. Connect using the portable file on each device. If route diagnostics show an actual desktop conflict, create a separate YAML using `--interface` with the verified interface name. Quote names containing spaces in the terminal. The same name may refer to a different adapter after a network change.
3. Check the actual client/core pairing with a real HTTPS request. The generator enables X25519-MLKEM768 for compatible Mihomo cores. Recent Xray and Mihomo versions can disagree on REALITY handshakes. [Mihomo REALITY settings](https://wiki.metacubex.one/en/config/proxies/tls/#reality-opts)

These rules send the listed private, loopback, and link-local destinations directly, and use the VPS for the remaining traffic that enters the client. LAN sharing is disabled. Editor and browser settings, competing VPNs, and the client's TUN/system-proxy mode determine which traffic enters the client.

### Linux CLI and headless hosts

Use the official [Mihomo binary](https://github.com/MetaCubeX/mihomo/releases) for the machine's architecture. To use a loopback HTTP/SOCKS proxy without changing the OS routing table, generate a separate YAML. Choose an available local port.

```bash
umask 077
mkdir -p secrets/mihomo
python3 .agents/skills/debian-xray-reality/scripts/clash_profile.py \
  --input secrets/vps.uri --output secrets/vps-headless.yaml --mixed-port 17890
mihomo -t -d "$PWD/secrets/mihomo" -f "$PWD/secrets/vps-headless.yaml"
mihomo -d "$PWD/secrets/mihomo" -f "$PWD/secrets/vps-headless.yaml"
```

With LAN sharing disabled, the mixed port serves the same machine. Point the desired program explicitly at `127.0.0.1:17890` using HTTP or SOCKS5. Stop the foreground process when finished. [Mihomo mixed port](https://wiki.metacubex.one/en/config/inbound/port/#mixed-port)

## Verify from each device

With the intended profile active, check [Cloudflare trace](https://1.1.1.1/cdn-cgi/trace) in the browser and compare `ip=` with the VPS's expected egress address. Open a normal HTTPS hostname to exercise DNS as well. On a public VPS with direct IPv4 egress this normally matches the VPS public IPv4. Provider NAT or IPv6 outbound may produce a different expected IP.

For **TUN** checks, bypass explicit HTTP/SOCKS proxy settings on these test requests so that the OS route is tested.

```bash
curl --noproxy '*' -fsS --max-time 15 https://1.1.1.1/cdn-cgi/trace | grep '^ip='
curl --noproxy '*' -fsS --max-time 15 -o /dev/null -w '%{http_code}\n' https://example.com/
```

```powershell
curl.exe --noproxy '*' -fsS --max-time 15 https://1.1.1.1/cdn-cgi/trace | Select-String '^ip='
curl.exe --noproxy '*' -fsS --max-time 15 -o NUL -w '%{http_code}\n' https://example.com/
```

For **system proxy**, use a browser that honors it. For a **CLI or app-specific probe**, pass the client's actual mixed or SOCKS port explicitly. Use `curl.exe` on Windows. This example uses the headless port above.

```text
curl --noproxy localhost,127.0.0.1 --proxy socks5h://127.0.0.1:17890 -fsS --max-time 15 https://1.1.1.1/cdn-cgi/trace
```

The same UUID can connect from multiple devices concurrently. Devices share the VPS bandwidth and quota. Use separate UUIDs if individual revocation matters.

## Troubleshoot by layer

| Observation | Check next |
| --- | --- |
| Server inactive or port absent | Inspect `systemctl status xray`, `journalctl -u xray -b -n 40`, and `ss -lntp` on the VPS. |
| Public TCP timeout | Check the provider firewall, host rules, address and listener. In PowerShell use `Test-NetConnection -ComputerName 203.0.113.10 -Port 443` with the real host and port. |
| TCP opens, REALITY reports a real certificate or resets | Confirm endpoint, UUID, SNI, public key, short ID, TCP/Vision, fingerprint, and core versions. Verify the TLS target from the VPS. |
| VPS-local or SSH-forwarded request works, direct client fails | Check the chosen route and competing VPNs. Use `Find-NetRoute -RemoteIPAddress 203.0.113.10` on Windows, `route -n get 203.0.113.10` on macOS, or `ip route get 203.0.113.10` on Linux with the real address. Verify the intended interface before binding the profile to it. |
| App shows connected but egress IP is unexpected | Check the rule group and connection mode. Test an IP and an HTTPS hostname separately. On mobile, compare Wi-Fi and mobile data. |

To isolate the public path, open a temporary SSH loopback forward. The same one-line command works in a macOS/Linux terminal and Windows PowerShell with OpenSSH.

```bash
ssh -NT -o ExitOnForwardFailure=yes -p 2222 -L 127.0.0.1:10443:127.0.0.1:443 root@203.0.113.10
```

In a private copy of the local client profile, change the node's `server` to `127.0.0.1` and its `port` to `10443`. Keep the original SNI, UUID, keys, and transport settings. Use a loopback-only standalone proxy and omit any outbound interface binding. An authenticated HTTPS response via this profile verifies the server path through SSH. Test the public endpoint separately, and close the SSH forward when done.

Share sanitized errors in issues. Keep server credentials and client URI/YAML out of screenshots and logs.
