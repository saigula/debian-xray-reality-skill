"""Run an authenticated HTTPS request through a generated REALITY node on loopback."""

from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
import uuid


SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/debian-xray-reality/scripts"
sys.path.insert(0, str(SCRIPTS))
import deploy


RESPONSE = b"REALITY loopback HTTPS verified\n"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(RESPONSE)))
        self.end_headers()
        self.wfile.write(RESPONSE)


def local_ports():
    with ExitStack() as sockets:
        bound = [sockets.enter_context(socket.socket()) for _ in range(3)]
        for listener in bound:
            listener.bind(("127.0.0.1", 0))
        return [listener.getsockname()[1] for listener in bound]


def verify_https(core, args, work):
    target_port, node_port, socks_port = local_ports()
    args.port = node_port
    certificate = work / "test.crt"
    key = work / "test.key"
    deploy.run(
        "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
        "-nodes", "-days", "1", "-subj", f"/CN={args.sni}",
        "-addext", f"subjectAltName=DNS:{args.sni},IP:127.0.0.1", "-keyout", key, "-out", certificate,
        capture=True,
    )
    private, public = deploy.x25519_keys(deploy.output(core, "x25519"))
    client_id, short_id = str(uuid.uuid4()), secrets.token_hex(8)
    config, _ = deploy.make_config(args, private, public, client_id, short_id)
    server = work / "server.json"
    server.write_text(config)
    deploy.run(core, "run", "-test", "-config", server)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http_server:
        http_thread = Thread(target=http_server.serve_forever, daemon=True)
        http_thread.start()
        try:
            config = json.loads(config)
            reality = config["inbounds"][0]
            reality["listen"] = "127.0.0.1"
            reality["streamSettings"]["realitySettings"]["target"] = f"127.0.0.1:{target_port}"
            config["inbounds"] += [
                {
                    "listen": "127.0.0.1", "port": target_port, "protocol": "dokodemo-door",
                    "settings": {"address": "127.0.0.1", "port": http_server.server_port, "network": "tcp"},
                    "streamSettings": {
                        "security": "tls",
                        "tlsSettings": {
                            "minVersion": "1.3", "alpn": ["h2", "http/1.1"],
                            "certificates": [{"certificateFile": str(certificate), "keyFile": str(key)}],
                        },
                    },
                },
                {"listen": "127.0.0.1", "port": socks_port, "protocol": "socks", "tag": "client"},
            ]
            # The loopback HTTPS fixture is the only private destination allowed by this test.
            config["outbounds"][0]["settings"] = {
                "finalRules": [{"action": "allow", "network": "tcp", "ip": ["127.0.0.1/32"], "port": target_port}],
            }
            config["outbounds"].append({
                "protocol": "vless", "tag": "node",
                "settings": {"vnext": [{
                    "address": "127.0.0.1", "port": node_port,
                    "users": [{"id": client_id, "flow": deploy.FLOW, "encryption": "none"}],
                }]},
                "streamSettings": {
                    "network": "raw", "security": "reality",
                    "realitySettings": {
                        "serverName": args.sni, "fingerprint": "chrome",
                        "password": public, "shortId": short_id,
                    },
                },
            })
            config["routing"] = {"rules": [{"type": "field", "inboundTag": ["client"], "outboundTag": "node"}]}
            test_config = work / "loopback.json"
            test_config.write_text(json.dumps(config))
            try:
                with (work / "core.log").open("w") as log:
                    core_process = subprocess.Popen(
                        [core, "run", "-config", test_config], stdout=log, stderr=subprocess.STDOUT,
                    )
                    try:
                        wait_for_client(core_process, socks_port)
                        result = deploy.run(
                            "curl", "--noproxy", "", "--proxy", f"socks5h://127.0.0.1:{socks_port}",
                            "--http1.1", "--cacert", certificate, "--max-time", "12", "-fsS",
                            f"https://127.0.0.1:{target_port}/", capture=True,
                        )
                    finally:
                        core_process.terminate()
                        core_process.wait(timeout=5)
            except (RuntimeError, subprocess.CalledProcessError) as error:
                print((work / "core.log").read_text(), file=sys.stderr)
                print(getattr(error, "stderr", ""), file=sys.stderr)
                raise
            if result.stdout.encode() != RESPONSE:
                raise RuntimeError("loopback probe did not return the expected response")
        finally:
            http_server.shutdown()
            http_thread.join()
    print(RESPONSE.decode().strip())


def wait_for_client(core_process, port):
    for _ in range(40):
        if core_process.poll() is not None:
            break
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.25)
    raise RuntimeError("the loopback Xray client did not start")


def main():
    args = deploy.parse_args(["--address", "203.0.113.10", "--sni", "cover.example.net"])
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        if len(sys.argv) == 2:
            core = Path(sys.argv[1]).resolve(strict=True)
        else:
            arch = deploy.output("dpkg", "--print-architecture")
            _, core = deploy.fetch_xray(work, arch, "v26.11.9")
        verify_https(core, args, work)


if __name__ == "__main__":
    main()
