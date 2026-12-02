"""Reject false equivalence in the saved-condition audit; no live collector."""
import copy
from pathlib import Path
import tempfile
import unittest
import prefill_loss_audit as audit


class ConditionAuditTests(unittest.TestCase):
    def test_diagnostic_proposal_is_not_an_executable_or_completed_gate(self):
        p = Path(__file__).resolve().parents[1] / 'docs/NEW_A_PREFILL_LOSS_MINIMAL_DIAGNOSTIC.proposal.json'
        value = audit.read(p)
        self.assertIn('NOT_EXECUTABLE', value['status'])
        self.assertIsNone(value['single_terminal_command'])
        self.assertFalse(value['overhead']['legacy_complete_gate_available_here'])
        orders = value['performance_proposal']['orders']
        for condition in value['functional_proposal']['conditions']:
            for position in range(4):
                self.assertEqual(sum(row[position] == condition for row in orders), 1)
        self.assertEqual(value['functional_proposal']['sessions'], 8)
        self.assertEqual(value['performance_proposal']['visits'], 16)

    def test_only_ephemeral_port_and_documented_wrapper_are_normalized(self):
        common = ['/installed/llama-server', '--threads', '4', '--threads-batch', '8', '--port', '1']
        c = ['taskset', '-c', '0,2,4,6,8,9,10,11', *common]
        h = c[:3] + ['/installed/llama_scx_child', '--phase-register-socket', '@dynamic', '--'] + common
        h[-1] = '2'
        self.assertEqual(audit.normalized_server(c), audit.normalized_server(h))
        h[-3] = '4'
        self.assertNotEqual(audit.normalized_server(c), audit.normalized_server(h))
        self.assertEqual(common[-1], '1')

    def test_missing_or_duplicate_port_and_wrong_mask_rejected(self):
        for argv in [['taskset', '-c', '0', '/bin/llama-server', '--port', '1'],
                     ['taskset', '-c', '0,2,4,6,8,9,10,11', '/bin/llama-server'],
                     ['taskset', '-c', '0,2,4,6,8,9,10,11', '/bin/llama-server', '--port', '1', '--port', '2']]:
            with self.assertRaises(RuntimeError):
                audit.normalized_server(argv)

    def test_affinity_and_policy_are_both_required_and_no_role_inference(self):
        rows = [dict(tid=7, starttime=9, affinity=[0, 2], policy=7)]
        result = audit.workers_summary(rows, [0, 2], 7)
        self.assertEqual(result['roles'], 'NOT_VERIFIED_OPENMP_ROLES')
        self.assertEqual(result['nice'], 'NOT_RECORDED')
        for cpus, policy in [([0], 7), ([0, 2], 0)]:
            with self.assertRaises(RuntimeError):
                audit.workers_summary(rows, cpus, policy)

    def test_host_different_settings_temperature_and_throttle_rejected(self):
        expected = dict(cpufreq={'0': {}})
        row = dict(settings=expected, temperature_c={'package': 50},
                   throttle={'counter': '20'}, frequency_khz={'0': '1200000'})
        result = audit.host_summary([row, copy.deepcopy(row)], expected)
        self.assertIn('not phase-resolved', result['scope'])
        for change in [dict(settings={}), dict(temperature_c={'package': 71}),
                       dict(throttle={'counter': '21'}), dict(throttle={'counter': '19'})]:
            bad = copy.deepcopy(row) | change
            with self.assertRaises(RuntimeError):
                audit.host_summary([row, bad], expected)

    def test_output_is_exclusive_and_preserves_original(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'result.json'
            audit.output_new(p, {'status': 'INCOMPLETE'})
            before = p.read_bytes()
            with self.assertRaises(FileExistsError):
                audit.output_new(p, {'status': 'PASS'})
            self.assertEqual(before, p.read_bytes())


if __name__ == '__main__':
    unittest.main()
