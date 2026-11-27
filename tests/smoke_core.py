"""Run an authenticated HTTPS request through a generated REALITY node on loopback."""

from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
from threading import Thread
import time
import uuid


SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/debian-xray-reality/scripts"
sys.path.insert(0, str(SCRIPTS))
import clash_profile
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


def start_http_server(stack, tls=None):
    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
    if tls is not None:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    stack.callback(thread.join)
    stack.callback(server.shutdown)
    return server.server_port


def local_ports():
    with ExitStack() as sockets:
        bound = [sockets.enter_context(socket.socket()) for _ in range(3)]
        for listener in bound:
            listener.bind(("127.0.0.1", 0))
        return [listener.getsockname()[1] for listener in bound]


def stop_core(process):
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def start_core(stack, core, config, logfile, port):
    log = stack.enter_context(logfile.open("w"))
    process = subprocess.Popen([core, "run", "-config", config], stdout=log, stderr=subprocess.STDOUT)
    stack.callback(stop_core, process)
    for _ in range(40):
        if process.poll() is not None:
            break
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.25)
    raise RuntimeError(f"the test Xray core did not listen on {port}")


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
    config, link = deploy.make_config(args, private, public, str(uuid.uuid4()), secrets.token_hex(8))
    server = work / "server.json"
    server.write_text(config)
    deploy.run(core, "run", "-test", "-config", server)

    _, _, client_id, query = clash_profile.parse_link(link)
    client = work / "client.json"
    client.write_text(json.dumps({
        "inbounds": [{"listen": "127.0.0.1", "port": socks_port, "protocol": "socks"}],
        "outbounds": [{
            "protocol": "vless",
            "settings": {"vnext": [{
                "address": "127.0.0.1", "port": node_port,
                "users": [{"id": client_id, "flow": query["flow"], "encryption": query["encryption"]}],
            }]},
            "streamSettings": {
                "network": "raw", "security": query["security"],
                "realitySettings": {
                    "serverName": query["sni"], "fingerprint": query["fp"],
                    "password": query["pbk"], "shortId": query["sid"],
                },
            },
        }],
    }))

    logs = [work / "server.log", work / "client.log"]
    try:
        with ExitStack() as stack:
            cover_port = start_http_server(stack)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(certificate, key)
            origin_port = start_http_server(stack, tls)

            config = json.loads(config)
            reality = config["inbounds"][0]
            reality["listen"] = "127.0.0.1"
            reality["streamSettings"]["realitySettings"]["target"] = f"127.0.0.1:{target_port}"
            config["inbounds"].append({
                "listen": "127.0.0.1", "port": target_port, "protocol": "dokodemo-door",
                "settings": {"address": "127.0.0.1", "port": cover_port, "network": "tcp"},
                "streamSettings": {
                    "security": "tls",
                    "tlsSettings": {
                        "minVersion": "1.3", "alpn": ["h2", "http/1.1"],
                        "certificates": [{"certificateFile": str(certificate), "keyFile": str(key)}],
                    },
                },
            })
            # The test allows only its own loopback origin through the VLESS server.
            config["outbounds"][0]["settings"] = {
                "finalRules": [{"action": "allow", "network": "tcp", "ip": ["127.0.0.1/32"], "port": origin_port}],
            }
            server.write_text(json.dumps(config))
            start_core(stack, core, server, logs[0], node_port)
            start_core(stack, core, client, logs[1], socks_port)
            result = deploy.run(
                "curl", "--noproxy", "", "--proxy", f"socks5h://127.0.0.1:{socks_port}",
                "--http1.1", "--cacert", certificate, "--max-time", "12", "-fsS",
                f"https://127.0.0.1:{origin_port}/", capture=True,
            )
            if result.stdout.encode() != RESPONSE:
                raise RuntimeError("loopback probe did not return the expected response")
    except (RuntimeError, subprocess.CalledProcessError) as error:
        for logfile in logs:
            if logfile.exists():
                print(logfile.read_text(), file=sys.stderr)
        print(getattr(error, "stderr", ""), file=sys.stderr)
        raise
    print(RESPONSE.decode().strip())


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
