"""Check credential provisioning without touching real deployment secrets."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class BootstrapTests(unittest.TestCase):
    def test_fresh_and_existing_environment(self):
        with TemporaryDirectory() as temporary:
            directory=Path(temporary)
            scripts=directory/"scripts"
            scripts.mkdir()
            script=scripts/"init_env.py"
            shutil.copyfile(Path(__file__).resolve().parents[1]/"scripts"/"init_env.py",script)
            env=directory/".env"
            def run(*args):
                return subprocess.run([sys.executable,str(script),*args],capture_output=True,text=True)
            self.assertEqual(run().returncode,0)
            initial=env.read_text()
            credentials=dict(line.split("=",1) for line in initial.splitlines())
            self.assertEqual(len({credentials[name] for name in
                                 ("POSTGRES_PASSWORD","SCP_DB_PASSWORD","SCP_ADMIN_TOKEN",
                                  "SCP_ACCESS_TOKEN")}),4)
            self.assertTrue(all(len(credentials[name])==64 for name in
                                ("POSTGRES_PASSWORD","SCP_DB_PASSWORD","SCP_ADMIN_TOKEN","SCP_ACCESS_TOKEN")))
            if os.name=="posix":
                self.assertEqual(stat.S_IMODE(env.stat().st_mode),0o600)
            self.assertNotEqual(run().returncode,0)
            self.assertEqual(env.read_text(),initial)
            # Simulate an existing deployment created before access tokens.
            initial="\n".join(line for line in initial.splitlines()
                              if not line.startswith("SCP_ACCESS_TOKEN="))
            env.write_text(initial)
            result=run("--add-access-token")
            self.assertEqual(result.returncode,0)
            upgraded=env.read_text()
            self.assertTrue(upgraded.startswith(initial+"\nSCP_ACCESS_TOKEN="))
            member=upgraded.split("SCP_ACCESS_TOKEN=")[1].strip()
            self.assertEqual(len(member),64)
            self.assertNotIn(member,result.stdout+result.stderr)
            self.assertEqual(run("--add-access-token").returncode,0)
            self.assertEqual(env.read_text(),upgraded)
