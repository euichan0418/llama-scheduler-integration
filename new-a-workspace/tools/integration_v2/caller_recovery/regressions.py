"""Run unchanged official tests even after their original fixture was installed.

The old failed-install test assumes a fresh namespace. Model only that existence
check as absent in the parent test process; all actual cleaned-environment admin
validation, failing sudo-call seam, partial files and next-visit rejection run.
No production source or installed receipt is resealed to repair a test fixture.
"""
import argparse
from pathlib import Path
from unittest.mock import patch
from caller_state import tests,admin_tests


def main():
    p=argparse.ArgumentParser();p.add_argument('--native-include',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    original=admin_tests.AdministratorTests.test_failed_install_preserves_partial_and_blocks_next_visit
    exists=Path.exists
    def fresh_namespace(self):
        root=Path(self.manifest['install_root'])
        def fixture_exists(path):return False if path==root else exists(path)
        with patch.object(Path,'exists',fixture_exists):original(self)
    with patch.object(admin_tests.AdministratorTests,'test_failed_install_preserves_partial_and_blocks_next_visit',fresh_namespace):return tests.main(a.output,a.native_include)


if __name__=='__main__':raise SystemExit(main())
