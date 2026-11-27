# VPS deployment

## Inputs and host checks

Identify the VPS and outside SSH port, server-side SSH listen port, Xray listen port, and the requested DNS hostname for REALITY. The installer supports Debian 13 with systemd and amd64 or arm64, a native BBR-capable kernel, an unused IPv4 listen port, Python 3, root privileges, and access to Debian APT mirrors and official Xray GitHub releases.

Verify a new SSH host fingerprint using the provider console or a previously trusted record. Use a key or SSH's interactive password prompt. Keep the active session available while checking a second login after firewall changes. If SSH reaches a VM through provider NAT, the external SSH port can differ from the port reported by `SSH_CONNECTION` on the VPS.

Choose a target that resolves and completes a certificate-verified TLS 1.3 connection from the VPS. REALITY uses the target hostname as SNI and connects to its TCP 443 port. With recent cores, also inspect the key exchange capabilities with `xray tls ping <sni>:443` when choosing or debugging a target. Test the intended client and release combination. [Project X REALITY documentation](https://xtls.github.io/en/config/transports/reality.html)

Before writing to an existing host, inspect the relevant paths and state. Keep provider-specific firewall rules, SSH access, unrelated listeners, and existing Xray credentials intact.

```bash
cat /etc/os-release
ss -lntp
sysctl net.ipv4.tcp_available_congestion_control net.ipv4.tcp_congestion_control net.core.default_qdisc
systemctl is-active xray nftables ufw firewalld
sudo nft list ruleset
```

## Run the installer over SSH

Use the following commands from the repository root after substituting the documentation-only IP address, ports, and hostname. The remote host runs the script and generates the private key. If Python 3 is absent, install it on the VPS with `apt-get update` and `apt-get install -y python3` first.

```bash
ssh -T -p 2222 root@203.0.113.10 \
  'python3 - --address 203.0.113.10 --sni cover.example.net --port 443 --manage-firewall --ssh-port 2222' \
  < .agents/skills/debian-xray-reality/scripts/deploy.py
```

With a non-root SSH account and passwordless sudo, the remote command can use `sudo -n python3 - …`. When sudo needs an interactive password, copy the script to a private location on the server, review it, and run it in an interactive SSH session with `sudo python3 /path/to/deploy.py …`. If sudo drops `SSH_CONNECTION`, the firewall check requires an identifiable sshd listener. For a socket-activated SSH listener, preserve that variable with `sudo --preserve-env=SSH_CONNECTION` if sudoers permits it.

- The script refreshes APT indexes and installs required packages. It selects the official GitHub latest stable release by default. Use `--version v26.11.9` to pin a known tag. It validates the asset SHA-256 against GitHub release metadata and extracts the core executable.
- Use `--manage-firewall --ssh-port LOCAL_SSH_PORT` for a fresh host on which the user wants an inbound-deny nftables firewall. The option requires a matching active SSH listener and an unused live ruleset. It creates an isolated table owned by `xray-reality-firewall.service`. The scope is incoming traffic, with loopback, established connections, ICMP, DHCP replies and the two TCP ports allowed.
- For a host with a firewall in use, omit both firewall flags and open the Xray port using the existing manager. Confirm the provider's network firewall permits the node port and the current SSH access.
- Existing Xray binaries, known config paths and service units trigger a stop before installation. Inspect and verify an existing deployment in place.

## Verify the installation

Use the actual node port in the listener check. When the optional firewall is active, check its table and initiate a second SSH connection before ending the first.

```bash
systemctl is-active xray
systemctl is-enabled xray
ss -lntp 'sport = :443'
sysctl net.ipv4.tcp_congestion_control net.core.default_qdisc
systemctl is-enabled xray-reality-firewall.service
nft list table inet xray_reality
```

Expect `bbr` and `fq`. The sysctl value `net.core.default_qdisc` controls the default qdisc. Use `tc qdisc show` to inspect the qdisc already in use on a particular network device. The service runs with a dynamic account, reads its private config through systemd credentials, and has the capability to bind privileged ports.

The installer saves the share URI to `/etc/xray-reality/client.uri` with root-only permissions. Transfer it privately over SSH as described in [clients](clients.md). An active service, a listener, or a successful TCP connect verifies only that layer. Conclude with a client HTTPS test and egress check.
