---
name: debian-xray-reality
description: Deploy or troubleshoot Xray-core VLESS + REALITY on a user-managed Debian 13 VPS, verify kernel BBR and optional nftables, and generate Clash Mi/Mihomo profiles for desktop and mobile. Use for Debian 13 节点部署、BBR、防火墙、Clash Mi 导入 or REALITY handshake diagnosis.
---

# Debian 13 Xray REALITY

Work on the VPS and clients the user identifies. A working deployment proceeds through an active listener, a successful client-authenticated HTTPS request, and a verified egress IP. Report which of those checks actually passed.

## Deploy on a fresh VPS

1. Identify the VPS address, external SSH port, available SSH authentication, requested listen port (default 443), and TLS target/SNI. Verify new SSH host keys against a trusted console or fingerprint. Use SSH keys or an interactive credential prompt. Collect relevant missing values from the user or their authorized workspace.
2. Inspect Debian version, Xray paths and service, the listen port, active firewalls, and server-side SSH port. Existing Xray setups should be inspected in place. For a fresh Debian 13 amd64/arm64 systemd host, follow [deployment](references/deploy.md) and run [deploy.py](scripts/deploy.py) on the VPS through SSH. The script verifies the official release asset, persistent/native BBR, generated config, and service-owned listener.
3. Use `--manage-firewall` when the user wants a new system firewall and the VPS has an unused ruleset. Specify the actual SSH listen port. On a host with an existing firewall, use its own manager to allow the node port. Verify a fresh SSH connection after applying rules and check any provider firewall separately.
4. Retrieve the client URI over the authenticated SSH connection into a private file. Display it in the chat only when the user explicitly asks for it. Keep the server private key on the server.

## Configure or test a client

- Use [clash_profile.py](scripts/clash_profile.py) to render a portable YAML from the generated URI. Start with the same unbound profile on Windows, macOS, Linux, and mobile. Import it into Clash Mi as a separate profile. Use a desktop interface binding only when a route check identifies the right interface. For headless Linux, generate a separate profile with `--mixed-port` for a loopback Mihomo proxy.
- Follow [client verification and troubleshooting](references/clients.md) for import, testing, and concurrent devices. A reachable TCP port or a green VPN switch alone leaves REALITY authentication unverified. Test HTTPS through the user's actual connection and compare the observed egress IP.
- Separate service state, TCP reachability, TLS/REALITY authentication, outbound internet access, and client routing when diagnosing failures. Compare a working VPS-local or SSH-forwarded probe with a direct client probe when necessary. Keep the requested SNI, port, and server state while isolating a client route conflict.

For backups, upgrades, credential changes, and failure recovery, read [operations](references/operations.md). Report any changed files or services, hand off the requested private client artifacts, and distinguish a verified client connection from an untested device or network.
