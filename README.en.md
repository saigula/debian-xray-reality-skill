# Debian Xray REALITY Skill

[简体中文](README.md)

Deploy Xray-core VLESS + REALITY with XTLS Vision on a fresh Debian 13 VPS and generate a portable Clash Mi profile for Windows, macOS, Linux, iOS, and Android.

- Verifies the official Xray release asset against GitHub's SHA-256 metadata and validates the server config.
- Enables native kernel BBR. An optional nftables service retains SSH and opens the node port on a fresh host.
- Generates credentials on the VPS, converts the URI to YAML locally, and verifies client HTTPS and egress.

## Use with Codex

Clone this repository and open it in Codex to use `$debian-xray-reality`. For personal installation, copy the `.agents/skills/debian-xray-reality` directory to `~/.agents/skills/` on macOS/Linux or `$HOME\.agents\skills\` on Windows. The standalone ZIP is available from GitHub Releases. [Codex skill locations](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Download](https://github.com/saigula/debian-xray-reality-skill/releases/latest)

> Use $debian-xray-reality to deploy on my Debian 13 VPS on TCP 443, verify BBR, retain SSH access, and prepare Clash Mi profiles for Windows, macOS, Linux, and mobile.

## Deploy and connect

The server needs Debian 13 (amd64 or arm64), systemd, Python 3.11+, root access, and a native BBR-capable kernel. Use a terminal on macOS/Linux or PowerShell with the Windows OpenSSH Client. Use the installer on a host you own or administer, and check that the provider console is available.

[Server deployment commands](.agents/skills/debian-xray-reality/references/deploy.md) · [Maintenance and recovery](.agents/skills/debian-xray-reality/references/operations.md)

| Client | Where to start |
| --- | --- |
| **Windows** | [Export in PowerShell](.agents/skills/debian-xray-reality/references/clients.md#windows-powershell), import into Clash Mi, and choose system proxy or TUN. TUN requires administrator privileges. |
| **macOS** | [Export in Terminal](.agents/skills/debian-xray-reality/references/clients.md#macos-and-linux-terminal), then import into Clash Mi and approve the system VPN prompt if shown. |
| **Linux desktop** | Install the appropriate Clash Mi amd64 package and import the same profile. [Clash Mi Linux guide](https://clashmi.app/guide/linux) |
| **Linux CLI / headless** | [Run Mihomo with a local HTTP/SOCKS port](.agents/skills/debian-xray-reality/references/clients.md#linux-cli-and-headless-hosts) using a supported binary for your architecture. |
| **iOS / Android** | Transfer the YAML privately to the phone, then [import in Clash Mi](.agents/skills/debian-xray-reality/references/clients.md#install-and-import). |

Devices can use the node concurrently and share the VPS bandwidth and quota. Store the generated URI and YAML as private access credentials. [Verify egress and troubleshoot](.agents/skills/debian-xray-reality/references/clients.md#verify-from-each-device)

## Tests

GitHub Actions tests profile generation across Windows, macOS, and Linux, including text encodings and paths with spaces and Unicode. The Linux job also validates the generated REALITY configuration with an authenticated HTTPS request on loopback using an official Xray core.

- Windows: `py -3 -m unittest discover -s tests -p test_clash_profile.py -v`
- macOS/Linux: `python3 -m unittest discover -s tests -v`

Client connectivity, public firewall access, and boot-time behavior require verification on the target devices and VPS. Include sanitized logs and OS, core, and client versions when reporting an issue.

[MIT license](LICENSE). Xray-core, Mihomo, and Clash Mi retain their upstream licenses.
