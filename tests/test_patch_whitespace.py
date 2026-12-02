#!/usr/bin/env python3
"""Full/shallow history fixtures for the unchanged strict whitespace check."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CHECK = Path(__file__).resolve().parents[1] / 'scripts/check_patch_whitespace.py'


class PatchWhitespaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='patch-history-test-')
        self.root = Path(self.temp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')
        (self.repo/'legacy.txt').write_text('preserved old whitespace  \n')
        self.commit('baseline')
        self.base = self.git('rev-parse', 'HEAD').stdout.strip()

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args, repo=None, check=True):
        return subprocess.run(['git', *args], cwd=repo or self.repo, capture_output=True, text=True, check=check)

    def commit(self, message):
        self.git('add', '.')
        self.git('-c', 'user.name=CI Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', message)

    def check_patch(self, base=None, repo=None):
        env = dict(os.environ)
        env.pop('PATCH_BASE_SHA', None)
        if base is not None:
            env['PATCH_BASE_SHA'] = base
        return subprocess.run([sys.executable, '-B', str(CHECK)], cwd=repo or self.repo,
                              env=env, capture_output=True, text=True)

    def add_clean(self):
        (self.repo/'new.txt').write_text('clean new change\n')
        self.commit('clean change')

    def test_unchanged_legacy_whitespace_is_not_a_new_patch(self):
        self.add_clean()
        result = self.check_patch(self.base)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_new_whitespace_is_still_rejected(self):
        self.add_clean()
        (self.repo/'new.txt').write_text('new bad whitespace  \n')
        self.commit('bad change')
        result = self.check_patch(self.base)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('trailing whitespace', result.stdout)

    def test_shallow_missing_parent_fails_then_full_history_checks_patch(self):
        self.add_clean()
        shallow = self.root/'shallow'
        self.git('clone', '--quiet', '--depth=1', self.repo.as_uri(), str(shallow))
        old_check = self.git('show', '--check', 'HEAD', repo=shallow, check=False)
        self.assertNotEqual(old_check.returncode, 0)
        self.assertIn('legacy.txt', old_check.stdout)
        result = self.check_patch(repo=shallow)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('history missing', result.stderr)
        self.git('fetch', '--quiet', '--unshallow', repo=shallow)
        result = self.check_patch(self.base, repo=shallow)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_real_root_commit_checks_all_content(self):
        result = self.check_patch('0'*40)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('legacy.txt', result.stdout)

    def test_new_branch_zero_base_uses_its_real_parent(self):
        self.add_clean()
        result = self.check_patch('0'*40)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)


if __name__ == '__main__':
    unittest.main()
