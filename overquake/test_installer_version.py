# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep the application path, desktop label and updater version aligned."""
from pathlib import Path
import ast
import hashlib
import os
import subprocess
import tempfile
import unittest


class InstallerVersion(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "requires Linux file modes")
    def test_reinstall_checks_launchability_and_inventory(self):
        script = Path(__file__).with_name("install-linux.sh")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "app"
            app.mkdir()
            (root / "install.sh").write_text(script.read_text())
            names = ("overquake", "quakezero.x86_64")
            for name in names:
                (app / name).write_bytes(b"fixture")
            digest = hashlib.sha256(b"fixture").hexdigest()
            (app / "SHA256SUMS.txt").write_text("".join(digest + "  " + name + "\n" for name in names))
            def run():
                return subprocess.run(["sh", "install.sh"], cwd=root, capture_output=True,
                    env=dict(os.environ, XDG_DATA_HOME=str(root / "my data"))).returncode
            self.assertEqual(run(), 0)
            self.assertEqual(run(), 0)
            dest = next((root / "my data/overquake").iterdir())
            desktop = root / "my data/applications/overquake.desktop"
            desktop.write_text("keep")
            for name in names:
                (dest / name).chmod(0o644)
                self.assertNotEqual(run(), 0)
                (dest / name).chmod(0o755)
            (dest / "SHA256SUMS.txt").write_bytes(b"")
            self.assertNotEqual(run(), 0)
            self.assertEqual(desktop.read_text(), "keep")

    def test_linux_version(self):
        root = Path(__file__).resolve().parent
        updater = ast.parse((root/"update_client.py").read_text(encoding="utf-8"))
        version = next(ast.literal_eval(node.value) for node in updater.body
                       if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                       and node.targets[0].id=="VERSION")
        tag = ".".join(map(str,version))
        install = (root/"install-linux.sh").read_text()
        self.assertIn('dest="$prefix/overquake/'+tag+'"', install)
        self.assertIn("Name=OverQuake v"+tag+"\n", install)
        self.assertIn("Existing v"+tag+" differs.", install)


if __name__ == "__main__":
    unittest.main()
