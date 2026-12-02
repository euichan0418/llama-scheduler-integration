# SPDX-License-Identifier: GPL-2.0
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class SignalTests(unittest.TestCase):
    def check_signal(self, number):
        with tempfile.TemporaryDirectory(prefix='h-signal-') as temporary:
            path = Path(temporary)
            (path/'checkpoint.json').write_text(json.dumps(dict(installation=temporary,
                effective=dict(cpus=sorted(os.sched_getaffinity(0))))))
            child = subprocess.run([sys.executable, '-B', str(HERE/'signal_owner.py'), temporary, str(number)],
                                   capture_output=True, text=True, timeout=15)
            self.assertEqual(child.returncode, 0, child.stdout+child.stderr)
            self.assertIn('PRODUCT_SIGNAL_CLEANUP_VERIFIED_NO_KERNEL', child.stdout)
            failure = json.loads((path/'failure.json').read_text())
            self.assertIn('H controller signal '+str(number), failure['primary'])
            self.assertFalse((path/'summary.json').exists())

    def test_actual_sigterm_controller_cleanup(self):
        self.check_signal(signal.SIGTERM)

    def test_actual_sigint_controller_cleanup(self):
        self.check_signal(signal.SIGINT)
