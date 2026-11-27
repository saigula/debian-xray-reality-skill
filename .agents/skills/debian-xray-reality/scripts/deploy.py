#!/usr/bin/env python3
"""Install Xray VLESS + REALITY on a fresh Debian 13 host."""

import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode
import uuid
from zipfile import BadZipFile, ZipFile


CONFIG_DIR = Path("/etc/xray-reality")
XRAY = Path("/usr/local/bin/xray")
SYSTEMD_DIR = Path("/etc/systemd/system")
SYSCTL = Path("/etc/sysctl.d/99-xray-reality.conf")
MODULES = Path("/etc/modules-load.d/xray-reality.conf")
FIREWALL = "xray-reality-firewall.service"
TABLE = "xray_reality"
BBR_SETTINGS = {"net.core.default_qdisc": "fq", "net.ipv4.tcp_congestion_control": "bbr"}
FLOW = "xtls-rprx-vision"
VERSION = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
KEY = re.compile(r"[A-Za-z0-9_-]{43}")
LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")
RELEASE_API = "https://api.github.com/repos/XTLS/Xray-core/releases"
RELEASE_DOWNLOAD = "https://github.com/XTLS/Xray-core/releases/download"

XRAY_UNIT = """[Unit]
Description=Xray VLESS REALITY
Wants=network-online.target
After=network-online.target

[Service]
DynamicUser=yes
User=xray-reality
LoadCredential=server.json:/etc/xray-reality/config.json
ExecStart=/usr/local/bin/xray run -config %d/server.json
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=strict
Restart=on-failure
RestartSec=3s

[Install]
WantedBy=multi-user.target
"""

FIREWALL_UNIT = f"""[Unit]
Description=nftables input policy for Xray REALITY and SSH
DefaultDependencies=no
Wants=network-pre.target
After=local-fs.target
Before=network-pre.target shutdown.target
Conflicts=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/xray-reality/firewall.nft
ExecReload=/usr/sbin/nft -f /etc/xray-reality/firewall.nft
ExecStop=/usr/sbin/nft destroy table inet {TABLE}

[Install]
WantedBy=sysinit.target
"""


def domain(value):
    name = value.rstrip(".").lower()
    parts = name.split(".")
    if (
        len(name) > 253 or len(parts) < 2
        or not all(LABEL.fullmatch(part) for part in parts)
        or parts[-1].isdigit()
    ):
        raise argparse.ArgumentTypeError("expected an ASCII DNS name")
    return name


def address(value):
    try:
        return str(ipaddress.IPv4Address(value))
    except ipaddress.AddressValueError:
        return domain(value)


def port_number(value):
    if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
        raise argparse.ArgumentTypeError("expected a port from 1 to 65535")
    return int(value)


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", required=True, type=address, help="public IPv4 address or DNS name")
    parser.add_argument("--sni", required=True, type=domain, help="existing TLS 1.3 target hostname")
    parser.add_argument("--port", type=port_number, default=443, help="listen port (default: 443)")
    parser.add_argument("--version", help="Xray release tag, e.g. v26.11.9 (default: GitHub latest release)")
    parser.add_argument("--manage-firewall", action="store_true", help="apply an inbound-deny nftables policy on a fresh host")
    parser.add_argument("--ssh-port", type=port_number, help="local SSH port to retain when managing the firewall")
    args = parser.parse_args(argv)
    if args.version and not VERSION.fullmatch(args.version):
        parser.error("--version must be a release tag such as v26.11.9")
    if args.manage_firewall and (args.ssh_port is None or args.ssh_port == args.port):
        parser.error("--manage-firewall requires --ssh-port distinct from --port")
    if args.sni == args.address:
        parser.error("--sni must differ from the public VPS address")
    return args


def run(*command, capture=False, check=True, timeout=None):
    return subprocess.run(
        command, check=check, capture_output=capture, text=True,
        stdin=subprocess.DEVNULL, timeout=timeout,
    )


def output(*command):
    return run(*command, capture=True).stdout.strip()


def listening(port):
    return output("ss", "-H", "-lntp", "sport", "=", f":{port}")


def download(url, destination):
    run(
        "curl", "--proto", "=https", "--proto-redir", "=https", "--location",
        "--fail", "--silent", "--show-error", "--connect-timeout", "10",
        "--max-time", "90", "--retry", "2", "--retry-all-errors", "--retry-max-time", "120",
        "--output", destination, url,
    )


def release_asset(release, asset, requested_version):
    tag = release.get("tag_name")
    if (
        not isinstance(tag, str) or not VERSION.fullmatch(tag)
        or release.get("draft") is not False or release.get("prerelease") is not False
        or (requested_version and tag != requested_version)
    ):
        raise RuntimeError("GitHub did not return the requested stable Xray release")
    matches = [item for item in release["assets"] if item["name"] == asset]
    if len(matches) != 1:
        raise RuntimeError(f"expected exactly one release asset named {asset}")
    digest = matches[0].get("digest")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise RuntimeError("release asset has no valid SHA-256 digest in GitHub metadata")
    return tag, f"{RELEASE_DOWNLOAD}/{tag}/{asset}", digest.removeprefix("sha256:")


def fetch_xray(work, arch, requested_version):
    asset = {"amd64": "Xray-linux-64.zip", "arm64": "Xray-linux-arm64-v8a.zip"}[arch]
    metadata = work / "release.json"
    endpoint = f"tags/{requested_version}" if requested_version else "latest"
    download(f"{RELEASE_API}/{endpoint}", metadata)
    tag, url, digest = release_asset(json.loads(metadata.read_text()), asset, requested_version)
    archive = work / asset
    download(url, archive)
    with archive.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != digest:
            raise RuntimeError("SHA-256 mismatch for the Xray archive")
    core = work / "xray"
    with ZipFile(archive) as package, package.open("xray") as data, core.open("wb") as executable:
        shutil.copyfileobj(data, executable)
    core.chmod(0o700)
    print(f"Verified Xray release {tag} ({arch}).", flush=True)
    return tag, core


def x25519_keys(result):
    fields = {}
    for line in result.splitlines():
        label, separator, value = line.partition(":")
        if separator:
            fields[re.sub("[^a-z]", "", label.lower())] = value.strip()
    private = fields.get("privatekey", "")
    public = fields.get("publickey") or fields.get("passwordpublickey") or fields.get("password", "")
    if not KEY.fullmatch(private) or not KEY.fullmatch(public) or private == public:
        raise RuntimeError("could not read Xray's X25519 key pair")
    return private, public


def make_config(args, private, public, client_id, short_id):
    config = {
        "log": {"loglevel": "warning"},
        "inbounds": [{
            "listen": "0.0.0.0",
            "port": args.port,
            "protocol": "vless",
            "settings": {
                "clients": [{"id": client_id, "flow": FLOW}],
                "decryption": "none",
            },
            "streamSettings": {
                "network": "raw",
                "security": "reality",
                "realitySettings": {
                    "target": f"{args.sni}:443",
                    "serverNames": [args.sni],
                    "privateKey": private,
                    "shortIds": [short_id],
                },
            },
        }],
        "outbounds": [{"protocol": "freedom"}],
    }
    query = urlencode({
        "encryption": "none", "flow": FLOW, "security": "reality", "sni": args.sni,
        "fp": "chrome", "pbk": public, "sid": short_id, "type": "tcp",
    })
    return json.dumps(config, indent=2) + "\n", f"vless://{client_id}@{args.address}:{args.port}?{query}#Debian-REALITY\n"


def verify_target(sni):
    result = run(
        "openssl", "s_client", "-connect", f"{sni}:443", "-servername", sni,
        "-verify_hostname", sni, "-verify_return_error", "-tls1_3", "-brief",
        capture=True, check=False, timeout=15,
    )
    if result.returncode or "TLSv1.3" not in result.stderr + result.stdout:
        raise RuntimeError(f"could not verify a TLS 1.3 handshake and certificate for {sni}:443")


def firewall_rules(ssh_port, xray_port):
    return f"""destroy table inet {TABLE}
table inet {TABLE} {{
    chain input {{
        type filter hook input priority filter; policy drop;
        iifname "lo" accept
        ct state established,related accept
        ct state invalid drop
        ip protocol icmp accept
        meta l4proto ipv6-icmp accept
        udp sport 67 udp dport 68 accept
        udp sport 547 udp dport 546 accept
        tcp dport {{ {ssh_port}, {xray_port} }} counter accept
    }}
}}
"""


def protect_existing_firewall(ssh_port):
    for unit in (
        "nftables.service", "ufw.service", "firewalld.service", "netfilter-persistent.service",
    ):
        if any(
            run("systemctl", action, "--quiet", unit, check=False).returncode == 0
            for action in ("is-active", "is-enabled")
        ):
            raise RuntimeError(f"{unit} already manages the firewall. Use its configuration to allow the node port.")
    if output("nft", "list", "ruleset") or any(
        output(command) for command in ("iptables-legacy-save", "ip6tables-legacy-save")
        if shutil.which(command)
    ):
        raise RuntimeError("existing firewall rules detected. Use the existing firewall to allow the node port.")
    connection = os.environ.get("SSH_CONNECTION", "").split()
    if connection and (len(connection) != 4 or connection[3] != str(ssh_port)):
        raise RuntimeError("--ssh-port must match the current SSH server-side port")
    listeners = listening(ssh_port)
    if not listeners:
        raise RuntimeError(f"no listener was found on the configured SSH port {ssh_port}")
    if not connection and not re.search(r'\("(?:sshd|sshd-session)",pid=\d+,', listeners):
        raise RuntimeError("could not identify the SSH listener. Retain SSH_CONNECTION or use the existing firewall.")


def read_boot_settings():
    settings = {}
    for line in output("/usr/lib/systemd/systemd-sysctl", "--cat-config", "--no-pager").splitlines():
        key, separator, value = line.strip().partition("=")
        if separator and not key.startswith(("#", ";")):
            key = key.strip().lstrip("-").strip().lstrip("/")
            first_separator = re.search(r"[/.]", key)
            if first_separator and first_separator.group() == "/":
                key = key.replace("/", ".")
            if key in BBR_SETTINGS:
                settings[key] = value.strip()
    return settings


def write_managed_file(undo, destination, data, mode=0o600):
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    undo.callback(destination.unlink, missing_ok=True)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        os.fchmod(stream.fileno(), mode)


def cleanup(*command):
    if run(*command, check=False).returncode:
        print(f"Rollback command failed: {command[0]} {command[1]}", file=sys.stderr)


def configure_bbr(undo):
    module = run("modinfo", "-F", "filename", "tcp_bbr", capture=True, check=False)
    if module.returncode == 0 and module.stdout.strip().startswith("/"):
        write_managed_file(undo, MODULES, b"tcp_bbr\n", 0o644)
    available = "net.ipv4.tcp_available_congestion_control"
    if "bbr" not in output("sysctl", "-n", available).split():
        run("modprobe", "tcp_bbr")
    if "bbr" not in output("sysctl", "-n", available).split():
        raise RuntimeError("the running kernel does not offer native BBR")
    if read_boot_settings() != BBR_SETTINGS:
        values = "".join(f"{key} = {value}\n" for key, value in BBR_SETTINGS.items())
        write_managed_file(undo, SYSCTL, values.encode(), 0o644)
        if read_boot_settings() != BBR_SETTINGS:
            raise RuntimeError("a later sysctl drop-in overrides BBR or fq at boot")
    for key, value in BBR_SETTINGS.items():
        previous = output("sysctl", "-n", key)
        if previous != value:
            undo.callback(cleanup, "sysctl", "-q", "-w", f"{key}={previous}")
            run("sysctl", "-q", "-w", f"{key}={value}")
        if output("sysctl", "-n", key) != value:
            raise RuntimeError(f"failed to confirm {key}={value}")
    print("Kernel BBR and default fq confirmed.", flush=True)


def preflight():
    if os.geteuid() != 0 or platform.system() != "Linux":
        raise RuntimeError("run the installer as root on the destination Debian 13 host")
    distro = platform.freedesktop_os_release()
    if (distro.get("ID"), distro.get("VERSION_ID")) != ("debian", "13"):
        raise RuntimeError("the installer supports Debian 13")
    if not Path("/run/systemd/system").is_dir():
        raise RuntimeError("a running systemd instance is required")
    arch = output("dpkg", "--print-architecture")
    if arch not in {"amd64", "arm64"}:
        raise RuntimeError(f"unsupported Debian architecture: {arch}")
    return arch


def check_fresh_install():
    managed = (
        CONFIG_DIR, XRAY, SYSCTL, MODULES, SYSTEMD_DIR / "xray.service",
        SYSTEMD_DIR / FIREWALL, Path("/etc/xray"), Path("/usr/local/etc/xray"),
    )
    if any(os.path.lexists(path) for path in managed) or shutil.which("xray"):
        raise RuntimeError("Xray or deployment files already exist. Inspect the current installation before changing it.")
    for unit in ("xray.service", FIREWALL):
        state = run("systemctl", "show", "--property=LoadState", "--value", unit, capture=True, check=False)
        if state.stdout.strip() != "not-found":
            raise RuntimeError(f"expected absent systemd unit {unit}; found {state.stdout.strip() or 'unknown state'}")


def start_enabled_unit(undo, unit):
    undo.callback(cleanup, "systemctl", "disable", "--now", unit)
    run("systemctl", "enable", "--now", unit)
    run("systemctl", "is-active", "--quiet", unit)
    run("systemctl", "is-enabled", "--quiet", unit)


def verify_xray_listening(port):
    for _ in range(20):
        pid = output("systemctl", "show", "--property=MainPID", "--value", "xray.service")
        if pid.isdecimal() and pid != "0" and f"pid={pid}," in listening(port):
            return
        time.sleep(0.25)
    raise RuntimeError(f"could not verify the Xray process is listening on TCP {port}")


def deploy(args, arch, work):
    check_fresh_install()
    packages = ["ca-certificates", "curl", "iproute2", "kmod", "openssl", "procps"]
    if args.manage_firewall:
        packages.append("nftables")
    os.environ["DEBIAN_FRONTEND"] = "noninteractive"
    run("apt-get", "-o", "Acquire::Retries=2", "update")
    run("apt-get", "-y", "--no-install-recommends", "install", *packages)
    if listening(args.port):
        raise RuntimeError(f"TCP {args.port} is already in use")
    if args.manage_firewall:
        protect_existing_firewall(args.ssh_port)
    verify_target(args.sni)
    tag, core = fetch_xray(work, arch, args.version)
    private, public = x25519_keys(output(core, "x25519"))
    config, uri = make_config(args, private, public, str(uuid.uuid4()), secrets.token_hex(8))
    staged_config = work / "server.json"
    staged_config.write_text(config, encoding="utf-8")
    result = run(core, "run", "-test", "-config", staged_config, capture=True, check=False)
    if result.returncode:
        raise RuntimeError("the downloaded Xray rejected the generated server config")
    if args.manage_firewall:
        rules = firewall_rules(args.ssh_port, args.port).encode()
        staged_rules = work / "firewall.nft"
        staged_rules.write_bytes(rules)
        run("nft", "-c", "-f", staged_rules)

    with ExitStack() as undo:
        undo.callback(cleanup, "systemctl", "daemon-reload")
        configure_bbr(undo)
        CONFIG_DIR.mkdir(mode=0o700)
        undo.callback(CONFIG_DIR.rmdir)
        write_managed_file(undo, XRAY, core.read_bytes(), 0o755)
        write_managed_file(undo, CONFIG_DIR / "config.json", config.encode())
        write_managed_file(undo, CONFIG_DIR / "client.uri", uri.encode())
        write_managed_file(undo, SYSTEMD_DIR / "xray.service", XRAY_UNIT.encode(), 0o644)
        if args.manage_firewall:
            write_managed_file(undo, CONFIG_DIR / "firewall.nft", rules)
            write_managed_file(undo, SYSTEMD_DIR / FIREWALL, FIREWALL_UNIT.encode(), 0o644)
        run("systemctl", "daemon-reload")
        start_enabled_unit(undo, "xray.service")
        verify_xray_listening(args.port)
        if args.manage_firewall:
            protect_existing_firewall(args.ssh_port)
            undo.callback(cleanup, "nft", "destroy", "table", "inet", TABLE)
            start_enabled_unit(undo, FIREWALL)
            run("nft", "list", "table", "inet", TABLE)
        undo.pop_all()

    print(f"Xray {tag} is listening on TCP {args.port} and enabled at boot.")
    if args.manage_firewall:
        print(f"The {FIREWALL} service is enabled. Reconnect over SSH to verify access.")
    print(f"Client link saved privately to {CONFIG_DIR / 'client.uri'}.")
    print("Verify a real client HTTPS request and its egress IP before reporting public connectivity.")


def main():
    args = parse_args(sys.argv[1:])
    try:
        arch = preflight()
        os.umask(0o077)
        with open("/run/lock/xray-reality-deploy.lock", "a") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError("another Xray deployment is in progress") from None
            with tempfile.TemporaryDirectory(prefix="xray-reality-") as work:
                deploy(args, arch, Path(work))
    except (RuntimeError, OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as error:
        print(f"Deployment failed: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Deployment interrupted.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
