"""Actual NTFS/DACL/owner proof. Elevated hosts are not acceptance."""
import ctypes
import os
import tempfile
from pathlib import Path
import unittest

from bs_skye_workbench.byte_verification import IntegrityError
from bs_skye_workbench.publication import open_publication, FINAL
from bs_skye_workbench.windows import WindowsApi, WindowsControlError
from test_publication import PublicationScenarios, ROOT

ELEVATED=os.name=="nt" and bool(ctypes.windll.shell32.IsUserAnAdmin())


@unittest.skipUnless(os.name=="nt" and not ELEVATED,"Requires non-elevated reference Windows")
class PrivatePublicationTests(PublicationScenarios,unittest.TestCase):
    def open(self):
        return open_publication(self.root,repository_root=ROOT)

    def test_lock_excludes_second_session(self):
        with self.open():
            with self.assertRaises(WindowsControlError):
                with self.open():
                    self.fail("second session acquired lock")


    def test_hardlink_refused(self):
        with self.open() as store:
            self.publish(store)
        alias=self.root.parent/"alias.zip"
        os.link(self.root/FINAL,alias)
        try:
            with self.assertRaises(WindowsControlError):
                with self.open():
                    self.fail("hardlink accepted")
        finally:
            alias.unlink()


    def test_dacl_protection_and_foreign_directory(self):
        # An ordinary unmarked directory containing an unknown file must not
        # be adopted regardless of inherited ACL.
        self.root.mkdir(mode=0o700)
        foreign=self.root/"foreign.txt"
        foreign.write_bytes(b"x")
        with self.assertRaises((IntegrityError,WindowsControlError)):
            with self.open():
                self.fail("foreign directory adopted")
        self.assertEqual(foreign.read_bytes(),b"x")




@unittest.skipUnless(ELEVATED,"Elevated-host negative control")
class ElevatedRefusalTests(unittest.TestCase):
    def test_elevated_refused_before_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"operation"
            with self.assertRaises(WindowsControlError):
                with open_publication(root,repository_root=ROOT):
                    self.fail("elevated host accepted")
            self.assertFalse(root.exists())


@unittest.skipUnless(os.name=="nt","Real Win32 handle contract")
class PublicationRootSharingTests(unittest.TestCase):
    def test_child_rename_while_root_pinned_no_replace_and_no_root_rename(self):
        # Real Windows handles even on the elevated CI host. Does not claim
        # owner/DACL acceptance; that remains the private publication gate.
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp).resolve()
            root=parent/"operation"
            root.mkdir(mode=0o700)
            api=WindowsApi()
            with api.handle(parent,directory=True):
                with api.handle(root,directory=True,security=True,publication_root=True):
                    stage=root/"package.pending"
                    final=root/"package.zip"
                    stage.write_bytes(b"original")
                    os.rename(stage,final)
                    self.assertEqual(final.read_bytes(),b"original")
                    stage.write_bytes(b"second")
                    with self.assertRaises(FileExistsError):
                        os.rename(stage,final)
                    self.assertEqual(final.read_bytes(),b"original")
                    self.assertEqual(stage.read_bytes(),b"second")
                    with self.assertRaises(OSError):
                        os.rename(root,parent/"moved")
                    self.assertTrue(root.is_dir())
                    stage.unlink()
                    final.unlink()

    def test_publication_share_not_available_for_files_or_unverified_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            api=WindowsApi()
            with self.assertRaises(WindowsControlError):
                with api.handle(root,directory=True,publication_root=True):
                    self.fail("unverified root accepted")
            with self.assertRaises(WindowsControlError):
                with api.handle(root/"file",directory=False,security=True,publication_root=True):
                    self.fail("file accepted")
