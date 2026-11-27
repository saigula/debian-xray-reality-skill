# Maintenance and recovery

## Backups and credentials

Protect `/etc/xray-reality/config.json` and `/etc/xray-reality/client.uri` when backing up a skill deployment. For other installs, use `systemctl cat xray` to find the active config path. A client URI or YAML grants node access to its bearer. Store exports under a private directory and include device profiles in public repositories only as synthetic fixtures.

SSH credentials and VLESS credentials are independent. A root password change affects later SSH logins and any saved SSH credentials. If a node share was exposed, replace its UUID in the Xray client list and re-export updated profiles. Verify other devices still connect after revocation. A leaked REALITY private key requires a new key pair and updated client public keys.

For SSH hardening, set up a key and confirm a second session can authenticate and administer the host before disabling password login. Keep access to the provider console. [OpenSSH configuration](https://man.openbsd.org/sshd_config)

## Updates

`apt-get update` refreshes package lists. Install Debian security updates using the host's normal APT update policy, and verify services after a reboot. The Xray core is installed separately in `/usr/local/bin/xray` and has a separate update cycle. [Debian periodic updates](https://wiki.debian.org/PeriodicUpdates) · [Official Xray releases](https://github.com/XTLS/Xray-core/releases)

For an Xray upgrade, keep a copy of the current binary and config, check the candidate's official digest, and validate the saved config with the candidate's `run -test -config` command. Replace the binary, restart `xray`, verify the listener and connect from the clients. Restore the prior binary and restart if the new core breaks the deployment. The fresh-host installer stops when it sees an existing install.

## Failed installation or firewall changes

The installer stages and validates Xray and nftables before activating them. During an ordinary reported failure, it disables units it attempted to activate, removes files it created, and restores changed runtime sysctl values. APT package and cache changes, and a kernel module that was loaded, can persist. After an abrupt interruption or rollback error, inspect the actual system state before retrying.

For recovery through the provider console, inspect `xray.service`, `xray-reality-firewall.service` (if used), and the `inet xray_reality` table. To remove only the firewall created by this skill, stop and disable `xray-reality-firewall.service`. If needed use `nft destroy table inet xray_reality` to remove that table alone. Preserve unrelated rules and retain an expected management path while applying changes.

Xray must be running for clients to connect. Enabling it at boot restores the listener on restart. Enabling the optional firewall service at boot restores its nftables rules. Keep the node port allowed when a different firewall owns host policy.

## Validate a new host

Before applying firewall changes, confirm provider console access and keep the original SSH session open. Verify a fresh SSH login and one client HTTPS request after installation. During a planned reboot or disposable-VM test, repeat the SSH, listener, BBR, firewall, and [client egress checks](clients.md#verify-from-each-device) after the machine starts. The repository's CI tests cover the profile converter, simulated deployment behavior, and Xray authenticated loopback traffic. Boot-time and provider network behavior are verified on the actual target host.
