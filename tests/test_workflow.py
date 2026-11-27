from contextlib import ExitStack
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from zipfile import ZipFile


SCRIPTS = Path(__file__).resolve().parents[1] / ".agents/skills/debian-xray-reality/scripts"
sys.path.insert(0, str(SCRIPTS))
import clash_profile
import deploy


ADDRESS = "203.0.113.10"
SNI = "cover.example.net"
IDENTIFIER = "00000000-0000-4000-8000-000000000001"
PRIVATE = "A" * 43
PUBLIC = "B" * 43
SHORT_ID = "0000000000000012"
TAG = "v26.11.9"


def options(*extra):
    return deploy.parse_args(["--address", ADDRESS, "--sni", SNI, *extra])


def config_and_link(*extra):
    return deploy.make_config(options(*extra), PRIVATE, PUBLIC, IDENTIFIER, SHORT_ID)


class ProfileTests(unittest.TestCase):
    def test_server_and_profiles_share_the_same_settings(self):
        config, uri = config_and_link("--port", "8443")
        server, port, client_id, query = clash_profile.parse_link(uri)
        self.assertEqual((server, port), (ADDRESS, 8443))
        inbound = json.loads(config)["inbounds"][0]
        self.assertEqual(inbound["settings"]["clients"][0], {"id": client_id, "flow": query["flow"]})
        reality = inbound["streamSettings"]["realitySettings"]
        self.assertEqual(reality["target"], f"{SNI}:443")
        self.assertEqual(reality["serverNames"], [query["sni"]])
        self.assertEqual(reality["shortIds"], [query["sid"]])
        self.assertNotIn(PRIVATE, uri)

        mobile = clash_profile.make_profile(uri, 'Test "node" # 1')
        desktop = clash_profile.make_profile(uri, 'Test "node" # 1', "en0")
        self.assertIn('      short-id: "0000000000000012"', mobile)
        self.assertIn("      support-x25519mlkem768: true", mobile)
        self.assertIn("  - MATCH,VPS", mobile)
        self.assertIn("allow-lan: false", mobile)
        self.assertNotIn(PRIVATE, mobile)
        self.assertNotIn("interface-name:", mobile)
        self.assertEqual(desktop.replace('    interface-name: "en0"\n', ""), mobile)

    def test_rejects_lost_or_ambiguous_authentication_fields(self):
        _, uri = config_and_link()
        wrong = (
            uri.replace("security=reality", "security=tls"),
            uri.replace(f"&sid={SHORT_ID}", ""),
            uri.replace(f"sid={SHORT_ID}", "sid=0001&sid=0002"),
            uri.replace(f"pbk={PUBLIC}", "pbk=wrong"),
            uri.replace("type=tcp", "type=ws"),
            uri.replace("type=tcp", "type=tcp&unexpected=value"),
        )
        for invalid in wrong:
            with self.subTest(uri=urlsplit(invalid).query.split("&")[-1]):
                with self.assertRaises(ValueError):
                    clash_profile.parse_link(invalid)

    def test_export_is_private_and_cannot_replace_an_existing_profile(self):
        _, uri = config_and_link()
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder) / "client.yaml"
            command = [sys.executable, SCRIPTS / "clash_profile.py", "--output", profile]
            result = subprocess.run(command, input=uri, capture_output=True, text=True, check=True)
            self.assertEqual(stat.S_IMODE(profile.stat().st_mode), 0o600)
            self.assertNotIn(IDENTIFIER, result.stdout)
            first = profile.read_bytes()
            result = subprocess.run(
                [*command, "--name", "Another node"], input=uri, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(profile.read_bytes(), first)


class ReleaseTests(unittest.TestCase):
    def test_x25519_output_labels(self):
        for label in ("Public key", "Password", "Password (PublicKey)"):
            with self.subTest(label=label):
                result = f"PrivateKey: {PRIVATE}\n{label}: {PUBLIC}\nHash32: ignored"
                self.assertEqual(deploy.x25519_keys(result), (PRIVATE, PUBLIC))

    def test_archive_is_extracted_only_after_digest_verification(self):
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as archive:
            archive.writestr("xray", b"test binary")
            archive.writestr("../unexpected", b"leave this entry inside the zip")
        zipped = buffer.getvalue()
        release = {
            "tag_name": TAG, "draft": False, "prerelease": False,
            "assets": [{"name": "Xray-linux-64.zip", "digest": f"sha256:{hashlib.sha256(zipped).hexdigest()}"}],
        }

        def download_fixture(url, destination):
            if url.endswith("/latest"):
                destination.write_text(json.dumps(release))
            else:
                self.assertEqual(url, f"{deploy.RELEASE_DOWNLOAD}/{TAG}/Xray-linux-64.zip")
                destination.write_bytes(zipped)

        with tempfile.TemporaryDirectory() as folder, patch.object(deploy, "download", download_fixture):
            work = Path(folder)
            tag, core = deploy.fetch_xray(work, "amd64", None)
            self.assertEqual((tag, core.read_bytes()), (TAG, b"test binary"))
            self.assertFalse((work / "unexpected").exists())
            core.unlink()
            release["assets"][0]["digest"] = "sha256:" + "0" * 64
            with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                deploy.fetch_xray(work, "amd64", None)
            self.assertFalse(core.exists())
            release["prerelease"] = True
            with self.assertRaisesRegex(RuntimeError, "stable Xray release"):
                deploy.fetch_xray(work, "amd64", None)


class FirewallTests(unittest.TestCase):
    def test_ports_and_isolated_table(self):
        rules = deploy.firewall_rules(2222, 443)
        self.assertIn("tcp dport { 2222, 443 }", rules)
        self.assertIn("destroy table inet xray_reality", rules)
        self.assertNotIn("flush ruleset", rules)
        self.assertIn("ct state established,related accept", rules)

    def test_mismatched_ssh_port_and_unknown_listener_are_refused(self):
        inactive = subprocess.CompletedProcess([], 1, "", "")
        with (
            patch.object(deploy, "run", return_value=inactive),
            patch.object(deploy, "output", return_value=""),
            patch.object(deploy.shutil, "which", return_value=None),
            patch.object(deploy, "listening", return_value='users:(("nginx",pid=23,fd=1))') as socket,
            patch.dict(os.environ, {"SSH_CONNECTION": "192.0.2.3 12345 203.0.113.10 2222"}),
        ):
            with self.assertRaisesRegex(RuntimeError, "current SSH"):
                deploy.protect_existing_firewall(22)
            with patch.dict(os.environ, {"SSH_CONNECTION": ""}):
                with self.assertRaisesRegex(RuntimeError, "identify the SSH listener"):
                    deploy.protect_existing_firewall(22)
                socket.return_value = 'users:(("sshd",pid=24,fd=1))'
                deploy.protect_existing_firewall(2222)

    def test_preexisting_rules_are_refused(self):
        inactive = subprocess.CompletedProcess([], 1, "", "")
        with patch.object(deploy, "run", return_value=inactive), patch.object(deploy, "output", return_value="table inet old {}"):
            with self.assertRaisesRegex(RuntimeError, "existing firewall"):
                deploy.protect_existing_firewall(2222)


class InstallTests(unittest.TestCase):
    def test_bbr_restore_on_failure_reuses_persistent_settings(self):
        runtime = {"net.core.default_qdisc": "pfifo_fast", "net.ipv4.tcp_congestion_control": "cubic"}

        def system(*args, **kwargs):
            if args[:3] == ("sysctl", "-q", "-w"):
                key, value = args[3].split("=")
                runtime[key] = value
            return subprocess.CompletedProcess(args, 0, "(builtin)", "")

        def query(*args):
            if args[-1] == "net.ipv4.tcp_available_congestion_control":
                return "cubic bbr"
            return runtime[args[-1]]

        before = runtime.copy()
        with (
            patch.object(deploy, "run", system),
            patch.object(deploy, "output", query),
            patch.object(deploy, "read_boot_settings", return_value=deploy.BBR_SETTINGS),
            patch.object(deploy, "write_managed_file") as write_file,
            self.assertRaisesRegex(RuntimeError, "test failure"),
            ExitStack() as undo,
        ):
            deploy.configure_bbr(undo)
            self.assertEqual(runtime, deploy.BBR_SETTINGS)
            raise RuntimeError("test failure")
        self.assertEqual(runtime, before)
        write_file.assert_not_called()

    def test_firewall_verification_failure_rolls_back_both_units_and_files(self):
        commands = []

        def system(*args, **kwargs):
            commands.append(args)
            if args[:3] == ("nft", "list", "table"):
                raise subprocess.CalledProcessError(1, args)
            return subprocess.CompletedProcess(args, 0, "", "")

        with tempfile.TemporaryDirectory() as folder, ExitStack() as mocks:
            work = Path(folder)
            core = work / "downloaded-core"
            core.write_bytes(b"tested binary")
            unit_dir = work / "units"
            unit_dir.mkdir()
            overrides = {
                "CONFIG_DIR": work / "config",
                "XRAY": work / "installed-xray",
                "SYSTEMD_DIR": unit_dir,
                "check_fresh_install": lambda: None,
                "listening": lambda port: "",
                "protect_existing_firewall": lambda port: None,
                "verify_target": lambda sni: None,
                "fetch_xray": lambda *args: (TAG, core),
                "output": lambda *args: f"PrivateKey: {PRIVATE}\nPassword (PublicKey): {PUBLIC}",
                "run": system,
                "configure_bbr": lambda undo: None,
                "verify_xray_listening": lambda port: None,
            }
            mocks.enter_context(patch.multiple(deploy, **overrides))
            with self.assertRaises(subprocess.CalledProcessError):
                deploy.deploy(options("--manage-firewall", "--ssh-port", "2222"), "amd64", work)
            self.assertFalse(deploy.CONFIG_DIR.exists())
            self.assertFalse(deploy.XRAY.exists())
            self.assertEqual(list(unit_dir.iterdir()), [])
            self.assertIn(("systemctl", "disable", "--now", deploy.FIREWALL), commands)
            self.assertIn(("nft", "destroy", "table", "inet", deploy.TABLE), commands)
            self.assertIn(("systemctl", "disable", "--now", "xray.service"), commands)
            self.assertEqual(commands[-1], ("systemctl", "daemon-reload"))


if __name__ == "__main__":
    unittest.main()
