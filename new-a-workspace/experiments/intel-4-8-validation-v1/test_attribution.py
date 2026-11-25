"""Reject misleading runtime pairs when outputs, requests or worker isolation differ."""
import copy
from pathlib import Path
import tempfile
import unittest

import attribution as study


class PairAuditTests(unittest.TestCase):
    def make_pair(self, out):
        fixture = next(f for f in study.read(study.measure.FIXTURES) if f["id"] == "heldout-1")
        protocol = {"arms": ["B0", "I"], "server_cpus": [0, 2, 4, 6, 8, 9, 10, 11], "portable": True}
        study.save(out / "fixtures.json", [fixture])
        replies = [{"index": i, "tokens": list(range(128)), "tokens_predicted": 128,
                    "tokens_evaluated": len(request["prompt"]),
                    "generation_settings": {"temperature": 0, "seed": 424242},
                    "timings": {"prompt_n": len(request["prompt"]), "predicted_n": 128,
                                "prompt_ms": 100, "predicted_ms": 900, "cache_n": 0}}
                   for i, request in enumerate(fixture["requests"])]
        measured = {"tokens": [r["tokens"] for r in replies], "elapsed_s": 1., "cpu_s": 4.,
                    "tokens_per_s": 1024., "request_timings": [r["timings"] for r in replies],
                    "window": {"http_start_ns": 1000000, "http_end_ns": 1001000000,
                               "before": {"ac": 1, "load": None, "threads": {"1/1": [2, 4]}, "load_clock_ns": 0},
                               "after": {"ac": 1, "load": None, "threads": {"1/1": [3, 7]}, "load_clock_ns": 1002000000}}}
        for arm in protocol["arms"]:
            folder = out / "ambient-01" / arm / "run"
            study.save(folder / "summary.json", {"status": "COHORT_PASS"})
            study.save(folder / "cleanup.json", {"returncode": 0, "forced_leader_kill": False, "live_group_members": []})
            study.save(folder / "cohorts.json", [{"fixture": fixture["id"], "payload": study.payload_for(fixture, 128),
                                                 "warmup": measured, "measured": measured}])
            for role in ("warmup", "measured"):
                study.save(folder / f"heldout-1-{role}-responses.json", replies)
                study.save(folder / f"heldout-1-{role}-runtime.json", {"workers": {"1": {"cpus": protocol["server_cpus"], "scheduler": 0}}})
        return protocol

    def test_accepts_only_exact_output_request_policy_and_cleanup_pairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            protocol = self.make_pair(out)
            result = study.audit_pair(out, 1, "ambient", protocol)
            self.assertEqual(result["I/B0_pct"], 0)
            self.assertEqual(result["output_correctness"], "PASS")
            folder = out / "ambient-01/I/run"
            cases = [
                ("heldout-1-measured-responses.json", lambda d: d[0]["tokens"].__setitem__(0, 999)),
                ("heldout-1-measured-responses.json", lambda d: d[0]["timings"].update(cache_n=1)),
                ("heldout-1-measured-runtime.json", lambda d: d["workers"]["1"].update(scheduler=7)),
                ("heldout-1-measured-runtime.json", lambda d: d["workers"]["1"].update(cpus=[0])),
                ("cleanup.json", lambda d: d.update(live_group_members=[999])),
                ("cohorts.json", lambda d: d[0]["payload"].update(temperature=1)),
            ]
            for filename, change in cases:
                path = folder / filename
                original = study.read(path)
                modified = copy.deepcopy(original)
                change(modified)
                study.save(path, modified)
                with self.subTest(filename=filename), self.assertRaises(RuntimeError):
                    study.audit_pair(out, 1, "ambient", protocol)
                study.save(path, original)


if __name__ == "__main__":
    unittest.main()
