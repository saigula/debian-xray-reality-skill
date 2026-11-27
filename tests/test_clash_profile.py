import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/debian-xray-reality/scripts/clash_profile.py"
CLIENT_ID = "00000000-0000-4000-8000-000000000001"
LINK = (
    f"vless://{CLIENT_ID}@203.0.113.10:443?encryption=none&flow=xtls-rprx-vision"
    "&security=reality&sni=cover.example.net&fp=chrome&pbk=" + "B" * 43
    + "&sid=0000000000000012&type=tcp#Fixture"
)


def convert(profile, *options, data=None):
    return subprocess.run(
        [sys.executable, SCRIPT, "--output", profile, *options],
        input=data,
        capture_output=True,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        check=False,
    )


class ProfileCommandTests(unittest.TestCase):
    def test_windows_and_unix_text_exports_generate_identical_utf8(self):
        fixtures = {
            "unix": (LINK + "\n").encode(),
            "crlf": (LINK + "\r\n").encode(),
            "utf8-bom": (LINK + "\r\n").encode("utf-8-sig"),
            "powershell": (LINK + "\r\n").encode("utf-16"),
        }
        with tempfile.TemporaryDirectory(prefix="VPS test ") as folder:
            outputs = []
            for name, content in fixtures.items():
                with self.subTest(encoding=name):
                    source = Path(folder) / f"节点 {name}.uri"
                    source.write_bytes(content)
                    profile = Path(folder) / f"配置 {name}.yaml"
                    result = convert(profile, "--input", source, "--name", "测试节点")
                    self.assertEqual(result.returncode, 0, result.stderr.decode())
                    self.assertNotIn(CLIENT_ID.encode(), result.stdout)
                    result = profile.read_bytes()
                    self.assertNotIn(b"\r", result)
                    self.assertFalse(result.startswith(b"\xef\xbb\xbf"))
                    self.assertIn('name: "测试节点"'.encode(), result)
                    self.assertNotIn(b"interface-name:", result)
                    self.assertNotIn(b"mixed-port:", result)
                    outputs.append(result)
            self.assertEqual(len(set(outputs)), 1)

    def test_export_does_not_replace_an_existing_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder) / "client.yaml"
            data = LINK.encode()
            result = convert(profile, data=data)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(profile.stat().st_mode), 0o600)
            first = profile.read_bytes()
            result = convert(profile, "--name", "Another node", data=data)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(profile.read_bytes(), first)

    def test_standalone_port_and_desktop_interface_are_opt_in(self):
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder) / "client.yaml"
            result = convert(profile, "--mixed-port", "17890", "--interface", "Ethernet 2", data=LINK.encode())
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            yaml = profile.read_text(encoding="utf-8")
            self.assertIn("\nmixed-port: 17890\n", yaml)
            self.assertIn("\nallow-lan: false\n", yaml)
            self.assertIn('    interface-name: "Ethernet 2"\n', yaml)

    def test_out_of_range_mixed_port_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as folder:
            profile = Path(folder) / "client.yaml"
            result = convert(profile, "--mixed-port", "65536", data=LINK.encode())
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(profile.exists())


if __name__ == "__main__":
    unittest.main()
