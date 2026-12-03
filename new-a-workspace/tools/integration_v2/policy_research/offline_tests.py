"""CI subset: no installed assets, compiler, kernel, sudo, LLM or HTTP required."""
import tempfile,unittest
from pathlib import Path
from . import tests

def main():
    with tempfile.TemporaryDirectory(prefix='policy-offline-')as t:
        tests.BUILD=Path(t);tests.EVIDENCE=Path(t)
        suite=unittest.TestSuite([
            unittest.defaultTestLoader.loadTestsFromTestCase(tests.Planning),
            tests.CampaignFlow('test_functional_gate_selection_resume_and_failure_stop'),
            tests.CampaignFlow('test_functional_failure_never_starts_performance'),
            tests.Admission('test_apps_are_advisory_and_actual_targets_still_block'),
        ])
        return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
if __name__=='__main__':raise SystemExit(main())
