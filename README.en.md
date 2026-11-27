# Debian Xray REALITY Skill

[简体中文](README.md)

A Codex skill for deploying Xray-core VLESS + REALITY with XTLS Vision on a fresh Debian 13 VPS and importing the resulting profiles into Clash Mi on desktop and mobile.

- Verifies the official Xray release asset against GitHub's SHA-256 metadata and validates the config before starting the service.
- Verifies native kernel BBR and persistent settings. An optional nftables service retains SSH and opens the node port on a fresh host.
- Generates client credentials on the VPS and writes private Clash Mi YAML profiles locally.
- Verifies a client HTTPS request and egress IP. Troubleshooting covers the public network path, REALITY authentication, and competing VPN routes.

## Use with Codex

Clone the repository and open it in Codex. The repo-scoped skill is available as `$debian-xray-reality`. For personal installation, copy the entire `.agents/skills/debian-xray-reality` directory to `~/.agents/skills/`. [Codex skill discovery documentation](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

You can also use the standalone skill ZIP from [GitHub Releases](https://github.com/saigula/debian-xray-reality-skill/releases/latest).

> Use $debian-xray-reality to deploy Xray on my Debian 13 VPS on TCP 443, verify BBR, retain SSH access, and prepare Clash Mi profiles for my Mac and phone.

## Use from a terminal

A target host needs Debian 13 (amd64 or arm64), systemd, Python 3, root privileges, and a native BBR-capable kernel. On existing installs, use the maintenance and troubleshooting steps.

1. [Deploy over SSH](.agents/skills/debian-xray-reality/references/deploy.md)
2. [Import and verify desktop and mobile clients](.agents/skills/debian-xray-reality/references/clients.md)
3. [Back up, update, and recover the server](.agents/skills/debian-xray-reality/references/operations.md)

Desktop and mobile can connect concurrently and share the VPS bandwidth and data allowance. Treat generated URIs and YAML as private access credentials.

## Tests

Run `python3 -m unittest discover -s tests -v` with Python 3.11+. GitHub Actions also verifies the generated REALITY configuration with an authenticated HTTPS request on loopback using an official Xray core. Include sanitized messages and operating system, core, and client versions when reporting an issue.

[MIT license](LICENSE). Xray-core, Mihomo, and Clash Mi retain their upstream licenses.
