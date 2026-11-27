# Clash Mi profiles and connection checks

## Export and import

Use an authenticated SSH command to read the generated URI on the server. Keep the destination private and choose a fresh filename before redirecting output. The examples use a documentation-only address.

```bash
umask 077
mkdir -p secrets
(
  set -C
  ssh -T -p 2222 root@203.0.113.10 'cat /etc/xray-reality/client.uri' > secrets/vps.uri
)
python3 .agents/skills/debian-xray-reality/scripts/clash_profile.py \
  --input secrets/vps.uri --output secrets/vps-mobile.yaml
```

A profile created without `--interface` works as the starting point for both desktop and mobile. Create a separate desktop profile with `--interface <verified-interface>` only if needed to select a specific network interface. The generator enables REALITY's X25519-MLKEM768 option for compatible Mihomo cores. Some Xray and Mihomo versions may still disagree on the handshake. Confirm the actual client/core pairing with a real request. [Mihomo REALITY settings](https://wiki.metacubex.one/en/config/proxies/tls/#reality-opts)

1. In Clash Mi, open **我的配置 → ＋ → 导入配置文件** and select the YAML. Transfer to mobile using a private method, such as AirDrop to Files on iPhone.
2. Select the imported profile and the **VPS** policy group, use **规则**, and connect. Approve the normal OS VPN prompt on the device if it appears. Connection mode and VPN permissions are controlled by the app and system.
3. Check that the app lists the intended node and try an HTTPS site. The YAML sends the listed private, loopback, and link-local destinations directly, and routes remaining matching traffic via the VPS. It leaves LAN sharing disabled. [Clash Mi user guide](https://clashmi.app/guide/)

## Verify from each device

In a browser on the connected device, open a public egress IP checker, for example [Cloudflare trace](https://1.1.1.1/cdn-cgi/trace). Check that the `ip=` value matches the VPS's expected internet egress. For a normal public VPS without NAT this is the advertised VPS address. Test a normal hostname as well to exercise DNS and HTTPS. A CLI test in TUN mode can use the same URLs:

```bash
curl --noproxy '*' -fsS --max-time 15 https://1.1.1.1/cdn-cgi/trace | grep '^ip='
curl --noproxy '*' -fsS --max-time 15 -o /dev/null -w '%{http_code}\n' https://example.com/
```

If the app offers system proxy only, test in the browser or direct curl to the known local HTTP/SOCKS proxy. TUN and system proxy route traffic differently. Record which mode was tested.

The same generated UUID can connect from multiple devices concurrently. Test both while connected, using Wi-Fi and mobile data as appropriate. Devices share the VPS bandwidth and quota. Separate UUIDs are useful when device-level revocation or traffic attribution matters.

## Troubleshoot by layer

| Observation | Check next |
| --- | --- |
| Server inactive or port absent | Inspect `systemctl status xray`, `journalctl -u xray -b -n 40`, and `ss -lntp` on the VPS. |
| Public TCP timeout | Check the provider firewall, local nftables rules, listening address, port and address. Recheck the external route. |
| TCP opens, REALITY reports a real certificate or resets | Confirm exact endpoint, UUID, SNI, public key, short ID, TCP/Vision, fingerprint, and core versions. Verify the TLS target from the VPS. |
| VPS-local or SSH-forwarded request works, direct client fails | Inspect client routing and competing VPNs before changing server or node parameters. On macOS use `route -n get <vps-ip>` and `scutil --nc list`. A `utun` route can indicate an existing tunnel. Check which physical interface is active before setting `interface-name`; it can change when the Mac switches networks. |
| App shows connected but websites fail | Test a public IP and a normal hostname separately. Check rule selection, DNS, and the egress IP. Switch between Wi-Fi and mobile data to isolate a mobile network path. |

To isolate the public path, keep an SSH session open with a temporary loopback forward.

```bash
ssh -NT -o ExitOnForwardFailure=yes -p 2222 \
  -L 127.0.0.1:10443:127.0.0.1:443 root@203.0.113.10
```

In a private copy of the local client profile, change the node's `server` to `127.0.0.1` and its `port` to `10443`. Keep the original SNI, UUID, keys, and transport settings. Omit the desktop interface binding for the loopback probe. Use a standalone client with a loopback HTTP/SOCKS port for the probe so the test and SSH traffic use different paths. An authenticated HTTPS response via this profile verifies the VPS service and its outbound access. Restore the public endpoint for the actual client test, and close the SSH forward when done.

Keep server credentials and client URI/YAML out of screenshots and issue logs. Share sanitized errors and distinguish VPS-local, tunneled, and direct external observations.
