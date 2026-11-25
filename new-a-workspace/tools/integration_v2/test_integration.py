"""Exercise identity and configuration gates without loading a model."""
import argparse
import copy
import importlib.util
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import runtime
import intel_experiment
import scx


class HostGuardTests(unittest.TestCase):
    def test_guard_does_not_use_disk_ram_or_sensors(self):
        with patch.object(intel_experiment.os, "getuid", return_value=1000), \
             patch.object(intel_experiment.os, "sched_getscheduler", return_value=os.SCHED_OTHER), \
             patch.object(intel_experiment, "text", side_effect=lambda p, *_: {"/sys/kernel/sched_ext/state": "disabled"}[p]), \
             patch.object(intel_experiment.shutil, "disk_usage", side_effect=AssertionError), \
             patch.object(intel_experiment, "temperatures", side_effect=AssertionError):
            intel_experiment.guard()

    def test_external_scheduler_and_root_remain_ineligible(self):
        with patch.object(intel_experiment.os, "getuid", return_value=1000), \
             patch.object(intel_experiment, "text", return_value="enabled"):
            with self.assertRaises(RuntimeError):
                intel_experiment.guard()
        with patch.object(intel_experiment.os, "getuid", return_value=0):
            with self.assertRaises(RuntimeError):
                intel_experiment.guard()


class ManifestTests(unittest.TestCase):
    def test_elf_gate_rejects_text_and_other_architecture(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "llama-server"
            path.write_text("#!/bin/false\n")
            with self.assertRaisesRegex(RuntimeError, "x86-64 ELF"):
                runtime.elf_identity(path)
            path.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00")
            with self.assertRaisesRegex(RuntimeError, "x86-64 ELF"):
                runtime.elf_identity(path)

    def test_seal_detects_stale_libggml(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = {"backend": "openmp", "markers": "all", "revision": "test-revision"}
            runtime.save(root / "inputs.json", inputs)
            runtime.save(root / "compile_commands.json", [])
            binary = root / "bin/libggml-cpu.so"
            binary.parent.mkdir()
            binary.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00")
            manifest = {"kind": "integration-v2", "status": "BUILD_PASS", "r_route": "semantic-prefill-reference",
                        "build_id": runtime.input_fingerprint(inputs),
                        "compile_commands_sha256": runtime.sha(root / "compile_commands.json"),
                        "artifacts": {binary.name: runtime.sha(binary)}}
            runtime.save(root / "manifest.json", manifest)
            with patch.object(runtime, "source_inputs", return_value=inputs):
                self.assertEqual(runtime.verify_build(root), manifest)
                binary.write_bytes(binary.read_bytes() + b"changed")
                with self.assertRaisesRegex(RuntimeError, "빌드 산출물"):
                    runtime.verify_build(root)
                manifest["r_route"] = "pre-R"
                runtime.save(root / "manifest.json", manifest)
                with self.assertRaisesRegex(RuntimeError, "빌드 소스 해시"):
                    runtime.verify_build(root)

    def test_effective_mismatch_rejects_disabled_pool(self):
        profile = {"pool": "roles", "threads": 5, "batch_threads": 6, "transport": "state",
                   "role_affinity": [[0, 2, 4, 6, 8, 10]]*2, "role_polls": [None, None],
                   "role_priorities": ["normal", "normal"]}
        with self.assertRaisesRegex(RuntimeError, "시작 설정"):
            runtime.verify_effective("NEWA_INTEGRATION_V2 pool=off attached=0 separate=0 transport=state generation=5 batch=6", profile)

    def test_collect_seals_both_failed_and_successful_raw_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "run"
            failure = run / "failure.json"
            runtime.save(failure, {"status": "FAILED"})
            out = root / "result.zip"
            runtime.collect_results(run, out)
            self.assertTrue(out.with_suffix(".zip.sha256").is_file())
            with runtime.zipfile.ZipFile(out) as archive:
                hashes = json.loads(archive.read("artifact-sha256.json"))
                self.assertEqual(hashes["failure.json"], runtime.sha(failure))
            (run / "model.gguf").write_bytes(b"GGUF")
            with self.assertRaisesRegex(RuntimeError, "결과 파일"):
                runtime.collect_results(run, root / "bad.zip")


class ResourceContractTests(unittest.TestCase):
    def effective(self, resource, amd=False, extra=(), topology=None):
        sys.path.insert(0, str(runtime.TOPOLOGY))
        from test_hybrid import detect
        import profiles
        detected = topology or (detect(p=6, e=0, vendor="AuthenticAMD", hybrid=False) if amd else detect())
        parser = argparse.ArgumentParser()
        runtime.add_configuration(parser)
        parser.set_defaults(action="doctor", relaxed_host_checks=False)
        args = parser.parse_args(["--resources", resource, "--pool", "roles", "--transport", "state", *extra])
        original_read = Path.read_text
        cpuinfo = "\n\n".join(f"processor: {c}\nflags: avx avx2 fma f16c sse4_2"
                                for c in detected["portable_plan"]["snapshot"]["usable_cpus"])
        def read_text(path, *args, **kwargs):
            return cpuinfo if str(path) == "/proc/cpuinfo" else original_read(path, *args, **kwargs)
        with patch.object(runtime, "detect", return_value=(detected, profiles)), patch.object(Path, "read_text", new=read_text):
            return runtime.resolve(args, {"backend": "openmp", "markers": "state-only", "r_route": "semantic-prefill-reference"})

    def test_explicit_intel48_and_legacy_auto_contracts(self):
        actual = self.effective("intel-4-8")
        self.assertEqual((actual["threads"], actual["batch_threads"], actual["policy"]), (4, 8, "phase-fixed"))
        contract = runtime.configuration_contract(actual)
        self.assertEqual(contract["p_representatives"], [0, 2, 4, 6])
        self.assertEqual(contract["e_cores"], [8, 9, 10, 11])
        self.assertEqual(len(contract["physical_cores"]), 8)
        for resource, amd in (("intel-fixed6", False), ("amd-5-6", True), ("auto", True)):
            with self.subTest(resource=resource, amd=amd):
                actual = self.effective(resource, amd)
                self.assertEqual((actual["threads"], actual["batch_threads"], actual["policy"]), (5, 6, "fixed6"))
                self.assertEqual(actual["resources"], "amd-5-6" if amd else "intel-fixed6")

    def test_hybrid_auto_runtime_shapes_and_http_parallel_independence(self):
        from test_hybrid import detect
        for p, e, batch in ((4, 8, 8), (6, 8, 10), (8, 8, 12), (8, 16, 16)):
            for resource in ("auto", "intel-hybrid-auto"):
                with self.subTest(p=p, e=e, resource=resource):
                    effective = self.effective(resource, topology=detect(p, e))
                    contract = runtime.configuration_contract(effective)
                    self.assertEqual((effective["resources"], effective["threads"], effective["batch_threads"]), ("intel-hybrid-auto", p, batch))
                    self.assertEqual((effective["threads_http"], contract["parallel"]), (8, 8))
                    self.assertEqual(effective["policy"], "phase-fixed")
                    self.assertEqual(len(effective["cpus"]), batch)
                    for policy in ("neutral", "prefill-pcore"):
                        _, metadata = scx.placement_input(effective["topology"]["portable_plan"], effective["cpus"], policy)
                        self.assertEqual(len(metadata["p_representatives"]), p)

    def test_hybrid_auto_policy_quota_and_nonhybrid_guards(self):
        from test_hybrid import collect, detect, fixture
        for policy in ("fixed6", "fixed5", "pressure"):
            with self.subTest(policy=policy), self.assertRaisesRegex(RuntimeError, "5/6"):
                self.effective("intel-hybrid-auto", extra=("--policy", policy))
        with self.assertRaisesRegex(RuntimeError, "임계값"):
            self.effective("intel-hybrid-auto", extra=("--policy", "adaptive"))
        value, evidence, extra = fixture()
        extra['cgroup']['cpu_max'] = '400000 100000'
        with self.assertRaisesRegex(RuntimeError, "할당량"):
            self.effective("auto", topology=collect.detection(value, evidence, extra))
        homogeneous = detect(p=8, e=0, hybrid=False)
        legacy = self.effective("auto", topology=homogeneous)
        self.assertEqual((legacy["resources"], legacy["threads"], legacy["batch_threads"]), ("intel-fixed6", 5, 6))
        with self.assertRaises(ValueError):
            self.effective("intel-hybrid-auto", topology=homogeneous)
        p_only = self.effective("auto", topology=detect(allowed=list(range(8))))
        self.assertEqual((p_only["threads"], p_only["batch_threads"], p_only["cpus"]), (4, 4, [0, 2, 4, 6]))

    def test_hybrid_auto_launch_uses_computed_threads_without_starting_server(self):
        from test_hybrid import detect
        effective = self.effective("intel-hybrid-auto", topology=detect(6, 8))
        sys.path.insert(0, str(runtime.SERVING))
        import runner
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            model = output / "model.gguf"
            model.write_bytes(b"test model; never loaded")
            args = SimpleNamespace(model=model, fixtures=["heldout-1"], tokens=1, sleep_idle=0,
                                   lifecycle=False, state_log=False, worker_log=False)
            fake = unittest.mock.Mock()
            fake.start.side_effect = RuntimeError("intentional stop before process creation")
            fake.cleanup = {"test_only": True}
            with patch.object(runner, "Server", return_value=fake), patch.object(runner, "free_port", return_value=12345), \
                 patch.object(runtime, "sha", return_value=runtime.MODEL_SHA):
                with self.assertRaisesRegex(RuntimeError, "before process creation"):
                    runtime.run_cohort(args, output, {"backend": "openmp"}, effective, output, threading.Event())
            launch = runtime.read(output / "launch.json")
            argv = launch["argv"]
            self.assertEqual(argv[2], ",".join(map(str, effective["cpus"])))
            for flag, value in (("--threads", 6), ("--threads-batch", 10), ("--threads-http", 8), ("--parallel", 8)):
                self.assertEqual(argv[argv.index(flag)+1], str(value))
            self.assertEqual(launch["environment"]["OMP_NUM_THREADS"], "10")
            fake.stop.assert_called_once()

    def test_hybrid_auto_worker_guard_rejects_affinity_or_policy_drift(self):
        effective = self.effective("intel-hybrid-auto")
        with tempfile.TemporaryDirectory() as tmp:
            directory, model = Path(tmp), Path(tmp) / "model.gguf"
            binary = directory / "bin/llama-server"
            manifest = {"backend": "openmp", "artifacts": {"llama-server": "server-sha", "libggml-cpu.so": "cpu-sha"}}
            libraries = [{"path": str(directory / "bin/libggml-cpu.so"), "sha256": "cpu-sha"},
                         {"path": "/usr/lib/libgomp.so.1"}]
            original_resolve, original_read, original_iterdir = Path.resolve, Path.read_text, Path.iterdir
            def resolve(path, *args, **kwargs):
                return binary if str(path) == "/proc/42/exe" else original_resolve(path, *args, **kwargs)
            def read_text(path, *args, **kwargs):
                return f"0-1 r--p 0 00:00 0 {model}\n" if str(path) == "/proc/42/maps" else original_read(path, *args, **kwargs)
            def iterdir(path):
                return iter([Path("/proc/42/task/42"), Path("/proc/42/task/43")]) if str(path) == "/proc/42/task" else original_iterdir(path)
            with patch.object(Path, "resolve", new=resolve), patch.object(Path, "read_text", new=read_text), \
                 patch.object(Path, "iterdir", new=iterdir), \
                 patch.object(os, "sched_getaffinity", return_value=set(effective["cpus"])) as affinity, \
                 patch.object(os, "sched_getscheduler", return_value=os.SCHED_OTHER) as scheduler:
                runtime.verify_loaded(directory, manifest, effective, model, 42, libraries)
                affinity.side_effect = lambda tid: {0} if tid == 43 else set(effective["cpus"])
                with self.assertRaisesRegex(RuntimeError, "CPU 마스크"):
                    runtime.verify_loaded(directory, manifest, effective, model, 42, libraries)
                affinity.side_effect = None
                scheduler.side_effect = lambda tid: 7 if tid == 43 else os.SCHED_OTHER
                with self.assertRaisesRegex(RuntimeError, "스케줄링 정책"):
                    runtime.verify_loaded(directory, manifest, effective, model, 42, libraries)

    def test_legacy_pressure_and_fixed6_reject_48(self):
        for policy in ("fixed6", "fixed5", "pressure"):
            with self.subTest(policy=policy), self.assertRaisesRegex(RuntimeError, "5/6"):
                self.effective("intel-4-8", extra=("--policy", policy))
        amd = self.effective("amd-5-6", True, ("--profile", "integrated-runtime-research"))
        self.assertEqual(amd["policy"], "pressure")

    def test_contract_rejects_silent_resource_thread_policy_mask_changes(self):
        actual = self.effective("intel-4-8")
        expected = runtime.configuration_contract(actual)
        runtime.validate_configuration(actual, expected)
        for key, value in (("resources", "intel-fixed6"), ("threads", 5), ("batch_threads", 6),
                           ("policy", "fixed6"), ("cpus", [0, 2, 4, 6, 8, 9]), ("transport", "off")):
            altered = copy.deepcopy(actual)
            altered[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, "사전 등록"):
                runtime.validate_configuration(altered, expected)

    def test_portable_selection_schedule_and_load_cpu_are_frozen(self):
        path = runtime.WORKSPACE / "experiments/amd-prefill-placement-ac-v1/measure.py"
        spec = importlib.util.spec_from_file_location("placement_measure_test", path)
        measure = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(measure)
        actual = self.effective("intel-4-8")
        with patch.object(measure.subprocess, "check_output", return_value=json.dumps({"effective": actual})) as doctor:
            protocol = measure.portable_protocol(Path("build"), "intel-4-8", 3, 9)
            argv = doctor.call_args.args[0]
            self.assertEqual(argv[argv.index("--resources") + 1], "intel-4-8")
            self.assertEqual(argv[argv.index("--pool") + 1], "roles")
        measure.validate_protocol(protocol)
        rows = list(measure.schedule(protocol))
        self.assertEqual(len(rows), 18)
        self.assertEqual(protocol["cpu25"]["cpu"], 9)
        for condition in ("ambient", "cpu25"):
            selected = [row for row in rows if row["condition"] == condition]
            for position in range(3):
                self.assertEqual({selected[i]["arm"] for i in range(position, 9, 3)}, {"linux", "neutral", "prefill-pcore"})
        changed = copy.deepcopy(protocol)
        changed["batch_threads"] = 6
        with self.assertRaises(RuntimeError):
            measure.validate_protocol(changed)
        automatic = self.effective("intel-hybrid-auto")
        for requested in ("auto", "intel-hybrid-auto"):
            with self.subTest(requested=requested), \
                 patch.object(measure.subprocess, "check_output", return_value=json.dumps({"effective": automatic})):
                generated = measure.portable_protocol(Path("build"), requested, 3, 9)
                measure.validate_protocol(generated)
                self.assertEqual(generated["resources"], "intel-hybrid-auto")
                self.assertEqual(generated["expected_configuration"]["resource_selection"]["logical_processors"], 16)
                changed = copy.deepcopy(generated)
                changed["expected_configuration"]["resource_selection"]["logical_processors"] = 20
                with self.assertRaises(RuntimeError):
                    measure.validate_protocol(changed)
        with tempfile.TemporaryDirectory() as tmp, patch.object(measure, "ac_online"), \
             patch.object(runtime, "main", side_effect=RuntimeError("contract mismatch")), \
             patch.object(measure.subprocess, "Popen") as loader:
            runtime.save(Path(tmp) / "identity.json", {"governors": {}})
            with self.assertRaisesRegex(RuntimeError, "contract mismatch"):
                measure.visit(Path(tmp)/"ambient-01/neutral", rows[1], protocol, Path("build"), Path("bundle"), Path("model"))
            loader.assert_not_called()


class PrefillPlacementTests(unittest.TestCase):
    def setUp(self):
        with patch.object(sys, "path", [str(runtime.TOPOLOGY), *sys.path]):
            from test_hybrid import detect
        self.intel = detect()["portable_plan"]
        self.amd = detect(p=6, e=0, vendor="AuthenticAMD", hybrid=False)["portable_plan"]
        self.selected = [0, 2, 4, 6, 8, 9]

    def sample(self, mode="prefill-pcore", variant="full", amd=False):
        plan = self.amd if amd else self.intel
        cpus = plan["selected_cpus"] if amd else self.selected
        reps = scx.p_representatives(plan, cpus)
        checkpoint = {"policy": mode, "variant": variant, "p_representatives": reps,
                      "effective": {"cpus": cpus, "topology": {"portable_plan": plan}}}
        eligible = bool(reps and mode == "prefill-pcore")
        rows = [{"cpu": c, "selected": [0, 0, 0, 3], "running": int(c in cpus)}
                for c in plan["snapshot"]["possible_cpus"]]
        rows[0]["selected"][0] = int(eligible)
        running = [{"cpu": r["cpu"], "by_phase": [0, r["running"], 0, 0]} for r in rows]
        proof = {"p_representatives": reps, "attempts": [0, 2 * int(eligible), 0, 0],
                 "hits": [0, int(eligible), 0, 0], "running_starts_by_cpu": running if variant == "full" else None}
        return checkpoint, {"cpus": rows, "prefill_pcore": proof}

    def test_i5_1240p_shape_and_homogeneous_amd_wire(self):
        for plan, selected, reps in ((self.intel, self.selected, [0, 2, 4, 6]),
                                     (self.amd, self.amd["selected_cpus"], [])):
            base, metadata = scx.placement_input(plan, selected, "observe")
            self.assertEqual(len(base), 12308)
            self.assertEqual(metadata, {})
            for policy in scx.PREFILL_PAIR:
                raw, metadata = scx.placement_input(plan, selected, policy)
                self.assertEqual(raw, base + struct.pack("<I", len(reps)))
                self.assertEqual(metadata["p_representatives"], reps)
                if reps:
                    self.assertEqual(struct.unpack_from("<4I", raw, 20), tuple(reps))
        with self.assertRaisesRegex(RuntimeError, "배치 계층"):
            scx.placement_input(self.intel, [0, 400], "prefill-pcore")

    def test_full_distinguishes_selected_cpu_and_actual_running_cpu(self):
        cp, stats = self.sample()
        proof = scx.audit_prefill(cp, stats)
        self.assertEqual(proof["status"], "PREFILL_IDLE_PCORE_SELECTED")
        self.assertEqual(proof["hits"], [0, 1, 0, 0])
        self.assertEqual(proof["running_starts"]["all"], [0, 6, 0, 0])
        self.assertEqual(proof["running_starts"]["on_p_representatives"], [0, 4, 0, 0])
        cp, stats = self.sample(variant="lite")
        self.assertIsNone(scx.audit_prefill(cp, stats)["running_starts"])

    def test_intel_auto_profile_through_runtime_and_checkpoint_encoding(self):
        with patch.object(sys, "path", [str(runtime.TOPOLOGY), *sys.path]):
            from test_hybrid import detect
            import profiles
        host = detect()
        parser = argparse.ArgumentParser()
        runtime.add_configuration(parser)
        args = parser.parse_args(["--pool", "roles", "--transport", "state"])
        args.action, args.relaxed_host_checks = "prepare-scx", True
        cpuinfo = "\n\n".join(f"processor : {i}\nflags : avx avx2 fma f16c sse4_2" for i in range(16))
        original_read = Path.read_text
        def read_text(path, *args, **kwargs):
            return cpuinfo if str(path) == "/proc/cpuinfo" else original_read(path, *args, **kwargs)
        with patch.object(runtime, "detect", return_value=(host, profiles)), patch.object(Path, "read_text", new=read_text):
            profile = runtime.resolve(args, {"backend": "openmp", "markers": "state-only", "r_route": "semantic-prefill-reference"})
        self.assertEqual((profile["resources"], profile["threads"], profile["batch_threads"]), ("intel-hybrid-auto", 4, 8))
        self.assertEqual(profile["cpus"], [0, 2, 4, 6, 8, 9, 10, 11])
        _, metadata = scx.placement_input(profile["topology"]["portable_plan"], profile["cpus"], "prefill-pcore")
        self.assertEqual(metadata["p_representatives"], [0, 2, 4, 6])
        limited = detect(allowed=[1, 3, 5, 7, 8, 9])["portable_plan"]
        self.assertEqual(scx.p_representatives(limited, [1, 3, 5, 7, 8, 9]), [1, 3, 5, 7])

    def test_other_amd_desktop_quota_and_controller(self):
        with patch.object(sys, "path", [str(runtime.TOPOLOGY), *sys.path]):
            from test_hybrid import detect
        parser = argparse.ArgumentParser()
        runtime.add_configuration(parser)
        args = parser.parse_args(["--reserve-controller"])
        args.action, args.relaxed_host_checks = "doctor", False
        manifest = {"backend": "openmp", "markers": "state-only", "r_route": "semantic-prefill-reference"}
        cpuinfo = "\n\n".join(f"processor: {i}\nflags: avx avx2 fma f16c sse4_2" for i in range(16))
        for n, smt, quota, expected in ((8, True, "max 100000", 6), (6, False, "max 100000", 5),
                                       (8, True, "300000 100000", 3)):
            with self.subTest(physical=n, smt=smt, quota=quota):
                host = detect(p=n, e=0, vendor="AuthenticAMD", hybrid=False, smt=smt)
                host["hardware"]["cgroup"]["cpu_max"] = quota
                with patch.object(runtime, "detect", return_value=(host, None)), patch.object(Path, "read_text", return_value=cpuinfo):
                    profile = runtime.resolve(args, manifest)
                self.assertEqual(len(profile["cpus"]), expected)
                self.assertEqual(profile["batch_threads"], expected)
                plan = host["portable_plan"]
                self.assertTrue(set(plan["snapshot"]["usable_cpus"]) - set(profile["cpus"]))
                self.assertEqual(scx.p_representatives(plan, profile["cpus"]), [])

    def test_zero_activity_is_reported_and_lite_has_no_residence_claim(self):
        for policy, amd, status in (("neutral", False, "NEUTRAL_CONTROL"),
                                    ("prefill-pcore", True, "NEUTRAL_FALLBACK_NO_P_REPRESENTATIVES"),
                                    ("prefill-pcore", False, "NO_ELIGIBLE_WAKEUP_OBSERVED")):
            cp, stats = self.sample(policy, amd=amd)
            proof = stats["prefill_pcore"]
            proof["attempts"][1] = proof["hits"][1] = stats["cpus"][0]["selected"][0] = 0
            self.assertEqual(scx.audit_prefill(cp, stats)["status"], status)
        proof["attempts"][1] = 1
        self.assertEqual(scx.audit_prefill(cp, stats)["status"], "ATTEMPTED_NO_IDLE_HIT")

    def test_reject_wrong_phase_impossible_hits_or_foreign_pcores(self):
        for field, value in (("attempts", [0, 2, 1, 0]), ("hits", [0, 3, 0, 0]),
                             ("p_representatives", [8, 9]), ("hits", [0, 0, 0, 0])):
            cp, stats = self.sample()
            stats["prefill_pcore"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(RuntimeError):
                scx.audit_prefill(cp, stats)
        for cp, stats in (self.sample("neutral"), self.sample(amd=True)):
            stats["prefill_pcore"]["attempts"][1] = 1
            with self.assertRaises(RuntimeError):
                scx.audit_prefill(cp, stats)

    def test_reject_missing_or_out_of_envelope_running_evidence(self):
        cp, stats = self.sample()
        stats["prefill_pcore"]["running_starts_by_cpu"][1]["by_phase"][1] = 1
        with self.assertRaises(RuntimeError):
            scx.audit_prefill(cp, stats)
        del stats["prefill_pcore"]["running_starts_by_cpu"]
        with self.assertRaises(RuntimeError):
            scx.audit_prefill(cp, stats)

    def test_detach_audit_checks_real_schema_and_receiver_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            checkpoint, stats = self.sample()
            checkpoint["effective"]["run_id"] = 51
            stats.update(instrumentation_mode="FULL", idle_handoff={"mode": "prefill-pcore", "attempts": [0]*4, "moved": [0]*4},
                         locality={"attempts": [0]*4, "hits": [0]*4}, live_monitor={"status": "PASS"}, events_export_error=0)
            for row in stats["cpus"]:
                row.update(mask_violations=0, tracking_failures=0, events_dropped=0)
            runtime.save(directory / "scheduler-stats.json", stats)
            runtime.save(directory / "checkpoint.json", checkpoint)
            (directory / "loader-exit.txt").write_text("0 0\n")
            state = directory / "sys-state"
            state.write_text("disabled\n")
            log = directory / "loader.log"
            receiver = "NEWA_STATE_RECEIVER run=51 sequence=7 rejected=0 idle=2 active=0 invalid=0"
            with patch.object(scx, "SCHED_EXT", state):
                log.write_text(receiver)
                self.assertEqual(runtime.verify_scx_completion(directory)["prefill_pcore"]["hits"], [0, 1, 0, 0])
                log.write_text(receiver.replace("rejected=0", "rejected=1"))
                with self.assertRaisesRegex(RuntimeError, "state-v2"):
                    runtime.verify_scx_completion(directory)

    def test_offline_pair_check_rejects_unmatched_visits_and_linux_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            targets = [Path(tmp) / p for p in scx.PREFILL_PAIR]
            for policy, target in zip(scx.PREFILL_PAIR, targets):
                cp, stats = self.sample(policy)
                admitted = {"policy": policy, "variant": "full", "prefill_pcore": scx.audit_prefill(cp, stats)}
                runtime.save(target / "summary.json", {"status": "COHORT_PASS", "scheduler": "SCHED_EXT",
                             "kernel_state_delivery": "VALID_EVENTS_AND_IDLE_OBSERVED", "kernel_handoff": admitted, "cohorts": 1})
                runtime.save(target / "effective.json", cp["effective"])
                runtime.save(target / "launch.json", {"build": {"build_id": "abc", "artifacts": {"server": "xyz"}},
                             "model_sha256": "same-model", "visit": {"tokens": 2, "state_log": True}})
                measured = {"tokens": [[18, 19]], "elapsed_s": 1.0, "cpu_s": 5.6, "tokens_per_s": 2.0,
                            "request_timings": [{"prompt_n": 32, "prompt_ms": 900, "predicted_n": 2, "predicted_ms": 100}]}
                runtime.save(target / "cohorts.json", [{"fixture": "example", "payload": {"prompt": [[16, 17]]},
                             "warmup": {"tokens": measured["tokens"]}, "measured": measured}])
            self.assertEqual(scx.check_pair(*targets)["status"], "PAIR_SMOKE_PASS")
            for filename, change in (("effective.json", lambda data: data.update(cpus=[1, 2])),
                                     ("launch.json", lambda data: data["visit"].update(state_log=False)),
                                     ("cohorts.json", lambda data: data[0]["payload"].update(prompt=[[20, 21]])),
                                     ("cohorts.json", lambda data: data[0]["measured"]["request_timings"][0].update(predicted_ms=0)),
                                     ("summary.json", lambda data: data.update(scheduler="SCHED_OTHER"))):
                path = targets[1] / filename
                original = path.read_text()
                changed = json.loads(original)
                change(changed)
                runtime.save(path, changed)
                with self.subTest(filename=filename), self.assertRaises(RuntimeError):
                    scx.check_pair(*targets)
                path.write_text(original)

    def test_dry_run_selected_child_reaps_gracefully_on_pidfd_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            launcher, ready, state = (directory / n for n in ("launcher", "ready", "state"))
            subprocess.run(["cc", "-I" + str(scx.SCHEDULER_HEADERS), str(scx.CODE / "llama_scx_child.c"),
                            "-o", str(launcher)], check=True)
            state.write_text("enabled\n")
            script = ("import os, pathlib, signal, sys; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0)); "
                      "pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); signal.pause()")
            proc = subprocess.Popen([str(launcher), "--dry-run", "--state-path", str(state), "--",
                                     sys.executable, "-c", script, str(ready)], start_new_session=True,
                                    stdout=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 5
                while not ready.is_file() or not ready.read_text():
                    self.assertIsNone(proc.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                pid = int(ready.read_text())
                self.assertEqual(os.sched_getscheduler(pid), os.SCHED_OTHER)
                runtime.stop_registered_child(SimpleNamespace(process=proc, cleanup_timeout=5), os.pidfd_open(pid))
                self.assertEqual(proc.returncode, 0)
                self.assertFalse(Path(f"/proc/{pid}").exists())
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
