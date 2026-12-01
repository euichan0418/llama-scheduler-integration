# SPDX-License-Identifier: GPL-2.0
import ctypes
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

library = ctypes.CDLL(str(Path(os.environ['NEWA_H_TEST_BUILD'])/'root-assets.so'))
library.root_chain.argtypes = [ctypes.c_char_p]
library.digest_matches.argtypes = [ctypes.c_char_p, ctypes.c_char_p]


class RootAssetTests(unittest.TestCase):
    def test_actual_hash_function_accepts_exact_bytes_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'asset'
            path.write_bytes(b'reviewed runtime bytes')
            digest = hashlib.sha256(path.read_bytes()).hexdigest().encode()
            self.assertEqual(library.digest_matches(os.fsencode(path), digest), 0)
            path.write_bytes(b'different runtime bytes')
            self.assertEqual(library.digest_matches(os.fsencode(path), digest), -1)

    def test_user_owned_runtime_is_not_a_privileged_asset(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'asset'
            path.write_text('user owned')
            self.assertEqual(library.root_chain(os.fsencode(path)), -1)

    def test_symlink_cannot_substitute_a_pinned_runtime_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'asset'
            path.symlink_to('/usr/bin/true')
            self.assertEqual(library.digest_matches(os.fsencode(path), b'0'*64), -1)

    def test_actual_system_root_chain_is_readable_without_installation(self):
        self.assertEqual(library.root_chain(os.fsencode(Path('/usr/bin/true').resolve())), 0)
