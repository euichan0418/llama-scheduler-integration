# SPDX-License-Identifier: GPL-2.0
"""Exercise the product signal handler in an isolated process, no inference."""
import os
from pathlib import Path
import signal
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2]/'tools'), str(HERE/'tests')]
from hybrid.cli import execute_owned
from test_session_process import MockAttachmentSession


class SignalSession(MockAttachmentSession):
    def http(self, method, endpoint, payload=None):
        self.event('PHASE', 1)
        self.event('ENTER', 4096)
        os.kill(os.getpid(), int(sys.argv[2]))
        raise AssertionError('Product signal handler did not run')


if __name__ == '__main__':
    try:
        execute_owned(Path(sys.argv[1]), SignalSession)
    except InterruptedError:
        assert SignalSession.captured.process.poll() is not None
        assert SignalSession.captured.native.poll() is not None
        print('PRODUCT_SIGNAL_CLEANUP_VERIFIED_NO_KERNEL')
    else:
        raise AssertionError('Signal cancellation was treated as success')
