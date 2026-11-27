#!/usr/bin/env python3
"""Convert this skill's VLESS + REALITY share link to a local Clash Mi profile."""

import argparse
from codecs import BOM_UTF16_BE, BOM_UTF16_LE
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit
from uuid import UUID


FLOW = "xtls-rprx-vision"
MAX_LINK_LENGTH = 4096
FIELDS = {"encryption", "flow", "security", "sni", "fp", "pbk", "sid", "type"}
LOCAL_RULES = (
    "DOMAIN-SUFFIX,local,DIRECT",
    "IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
    "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
    "IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
    "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
    "IP-CIDR,169.254.0.0/16,DIRECT,no-resolve",
    "IP-CIDR6,::1/128,DIRECT,no-resolve",
    "IP-CIDR6,fc00::/7,DIRECT,no-resolve",
    "IP-CIDR6,fe80::/10,DIRECT,no-resolve",
)


def parse_link(link):
    link = link.strip()
    if len(link) > MAX_LINK_LENGTH or any(char.isspace() for char in link):
        raise ValueError("expected one VLESS URI on a single line")
    try:
        uri = urlsplit(link)
        server, port = uri.hostname, uri.port
        client_id = str(UUID(uri.username or ""))
        fields = parse_qs(uri.query, keep_blank_values=True, strict_parsing=True, max_num_fields=32)
    except ValueError:
        raise ValueError("invalid VLESS URI endpoint, UUID, or query") from None
    if (
        uri.scheme != "vless" or not server or not port or uri.password is not None
        or uri.path or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", server)
    ):
        raise ValueError("expected a VLESS UUID, IPv4/DNS endpoint, and port")
    if set(fields) - FIELDS or any(len(values) != 1 for values in fields.values()):
        raise ValueError("unsupported or duplicate VLESS parameter")
    query = {key: values[0] for key, values in fields.items()}
    if not (
        query.get("encryption", "none") == "none"
        and query.get("flow") == FLOW
        and query.get("security") == "reality"
        and query.get("type") in {"tcp", "raw"}
        and query.get("fp") in {"chrome", "firefox", "safari"}
    ):
        raise ValueError("expected RAW/TCP, REALITY, Vision and a supported client fingerprint")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", query.get("sni", "")):
        raise ValueError("missing or invalid REALITY SNI")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", query.get("pbk", "")):
        raise ValueError("missing or invalid REALITY public key")
    if not re.fullmatch(r"(?:[a-fA-F0-9]{2}){1,8}", query.get("sid", "")):
        raise ValueError("REALITY short ID must contain 2–16 hexadecimal characters in pairs")
    return server, port, client_id, query


def make_profile(link, name, interface=None, *, mixed_port=None):
    server, port, client_id, query = parse_link(link)
    if not name.strip() or not name.isprintable() or name.upper() in {"VPS", "DIRECT", "REJECT", "GLOBAL", "PASS", "COMPATIBLE", "REJECT-DROP"}:
        raise ValueError("choose a printable node name distinct from the built-in policies and VPS group")
    if interface is not None and (not interface or not interface.isprintable() or interface.strip() != interface):
        raise ValueError("invalid interface name")
    node = json.dumps(name, ensure_ascii=False)
    lines = [
        "mode: rule",
        "allow-lan: false",
        "log-level: warning",
    ]
    if mixed_port is not None:
        lines.append(f"mixed-port: {mixed_port}")
    lines.extend([
        "",
        "proxies:",
        f"  - name: {node}",
        "    type: vless",
        f"    server: {json.dumps(server)}",
        f"    port: {port}",
        f"    uuid: {json.dumps(client_id)}",
        "    network: tcp",
        "    udp: true",
        "    tls: true",
        f"    flow: {FLOW}",
        f"    servername: {json.dumps(query['sni'])}",
        f"    client-fingerprint: {json.dumps(query['fp'])}",
    ])
    if interface is not None:
        lines.append(f"    interface-name: {json.dumps(interface, ensure_ascii=False)}")
    lines.extend([
        "    reality-opts:",
        f"      public-key: {json.dumps(query['pbk'])}",
        f"      short-id: {json.dumps(query['sid'])}",
        "      support-x25519mlkem768: true",
        "",
        "proxy-groups:",
        "  - name: VPS",
        "    type: select",
        f"    proxies: [{node}]",
        "",
        "rules:",
        *(f"  - {rule}" for rule in LOCAL_RULES),
        "  - MATCH,VPS",
        "",
    ])
    return "\n".join(lines)


def read_link(source):
    byte_limit = 4 * MAX_LINK_LENGTH + 3
    data = source.read(byte_limit + 1)
    if len(data) > byte_limit:
        raise ValueError("input URI is too long")
    encoding = "utf-16" if data.startswith((BOM_UTF16_LE, BOM_UTF16_BE)) else "utf-8-sig"
    return data.decode(encoding, errors="strict")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="private input URI file (default: stdin)")
    parser.add_argument("--output", type=Path, required=True, help="new private YAML file")
    parser.add_argument("--name", default="Debian VPS · REALITY", help="client node name")
    parser.add_argument("--interface", help="optional verified desktop outbound interface")
    parser.add_argument("--mixed-port", type=int, help="optional loopback HTTP/SOCKS port for standalone Mihomo")
    args = parser.parse_args()
    if args.mixed_port is not None and not 1 <= args.mixed_port <= 65535:
        parser.error("--mixed-port must be between 1 and 65535")
    try:
        if args.input:
            with args.input.open("rb") as source:
                link = read_link(source)
        else:
            link = read_link(sys.stdin.buffer)
        profile = make_profile(link, args.name, args.interface, mixed_port=args.mixed_port)
        descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as destination:
                destination.write(profile)
        except BaseException:
            args.output.unlink(missing_ok=True)
            raise
    except (OSError, ValueError) as error:
        print(f"Profile conversion failed: {error}", file=sys.stderr)
        return 1
    print(f"Saved Clash Mi profile to {args.output}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
