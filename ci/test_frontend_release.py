"""Filesystem transitions tested without a GitHub token, Docker or a sandbox guest."""
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest

from frontend_release import VERSION, current, prepare, recover, rollback, select, switch, write_state


@unittest.skipUnless(os.name == "posix", "The deployed selector uses Linux directory fsync and symlinks")
class FrontendTransitionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old = self.revision("1", b"old HTML")
        select(self.root, self.old)
        self.new = self.revision("2", b"candidate HTML")

    def revision(self, digit, html, extra=None):
        commit = digit * 40
        files = {"website/index.html": html, "website/dashboard/reports.html": b"reports",
                 "website/dashboard/home.html": b"home", "website/version.json": json.dumps({"commit":commit}).encode()}
        files.update(extra or {})
        manifest = {"format":"cfd-staging-candidate-v1","commit":commit,
                    "sha256":{p:hashlib.sha256(b).hexdigest() for p,b in files.items()}}
        files["release-manifest.json"] = json.dumps(manifest).encode()
        archive = self.root/(digit+".tar")
        with tarfile.open(archive,"w") as t:
            for p,b in files.items():
                item=tarfile.TarInfo(p)
                item.size=len(b)
                t.addfile(item,io.BytesIO(b))
        return prepare(self.root,archive,commit,hashlib.sha256(archive.read_bytes()).hexdigest())

    def test_stage_failure_restores_old_bytes_and_blocks_a_retry(self):
        def verify(name):
            self.assertEqual(current(self.root),name)
            if name == self.new:
                raise ValueError("browser check failed")
        with self.assertRaisesRegex(ValueError,"browser check failed"):
            switch(self.root,self.new,verify)
        self.assertEqual((self.root/"current/index.html").read_bytes(),b"old HTML")
        with self.assertRaisesRegex(ValueError,"rolled back"):
            switch(self.root,self.new,verify)

    def test_success_then_explicit_rollback(self):
        seen=[]
        switch(self.root,self.new,seen.append)
        doc=json.loads((self.root/"current"/VERSION).read_bytes())
        self.assertEqual(doc["frontend_commit"],"2"*40)
        rollback(self.root,seen.append)
        self.assertEqual(seen,[self.new,self.old])
        self.assertEqual(current(self.root),self.old)

    def test_recover_interrupted_selection(self):
        write_state(self.root/"pending.json",{"previous":self.old,"candidate":self.new})
        select(self.root,self.new)
        recover(self.root)
        self.assertEqual(current(self.root),self.old)
        self.assertFalse((self.root/"pending.json").exists())

    def test_reject_changed_digest_changed_install_and_reserved_routes(self):
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            prepare(self.root,self.root/"2.tar","2"*40,"a"*64)
        with self.assertRaisesRegex(ValueError,"Unqualified"):
            self.revision("3",b"bad",{"website/api/session.js":b"unexpected path"})
        with self.assertRaisesRegex(ValueError,"Unsafe"):
            self.revision("4",b"bad",{"../escape":b"no"})
        p=self.root/"versions"/self.new/"index.html"
        p.chmod(0o600)
        p.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"Installed bytes changed"):
            self.revision("2",b"candidate HTML")
