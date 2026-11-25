#!/usr/bin/env python3
"""Intel Linux-only B0/I exploration; explicitly not the AMD pressure-profile replica."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import statistics
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
WS = HERE.parents[1]
sys.path[:0] = [str(WS / "experiments/amd-prefill-placement-ac-v1")]
import measure
import analyze as placement_analysis
import runtime
from intel_experiment import clean_env, guard, payload_for, read, require, save, sha, temperatures, validate_body
sys.path.insert(0, str(runtime.SERVING))
import runner

B0_REV = "7a2db1a0cf38e5f4eb278a58c3903d295258d0ea"
BUILD = WS / "state/integration-v2/builds/openmp-state-only-c6bf6455adfb"
BASE = WS / "state/intel/builds/4b02721135846388"
MODEL = WS.parents[1] / "model.gguf"
CANCEL = threading.Event()


def options():
    parser = runtime.ArgumentParser()
    runtime.add_configuration(parser)
    parser.set_defaults(action="doctor", relaxed_host_checks=False)
    return parser.parse_args(["--resources", "intel-4-8", "--profile", "unified-conservative",
                              "--policy", "phase-fixed", "--pool", "roles", "--transport", "state"])


def verify_b0():
    complete = read(BASE / "complete.json")
    require(complete["status"] == "BUILD_PASS" and complete["baseline_commit"] == B0_REV, "B0 provenance mismatch")
    require(sha(BASE / "inputs.json") == complete["inputs_sha256"], "B0 input manifest changed")
    require(runtime.run_capture(["git", "-C", str(BASE / "baseline-git"), "rev-parse", B0_REV + "^{commit}"]) == B0_REV,
            "Historical B0 commit unavailable")
    for name, digest in read(BASE / "B0-source-sha256.json").items():
        require(sha(BASE / "source-B0" / name) == digest, "B0 source changed: " + name)
    artifacts = {name: digest for name, digest in complete["binary_sha256"].items() if "/build-B0/" in name}
    require(len(artifacts) >= 8 and all(sha(Path(p)) == digest for p, digest in artifacts.items()), "B0 ELF changed")
    return {"revision": B0_REV, "artifacts": artifacts, "binary": str(BASE / "build-B0/bin/llama-server"),
            "inputs_sha256": sha(BASE / "inputs.json"), "cmake": read(BASE / "B0-configure-command.json"),
            "compile_commands_sha256": sha(BASE / "build-B0/compile_commands.json"),
            "overlay": complete["baseline_overlay"]}


def schedule(blocks):
    return [{"block": block, "condition": condition, "arm": arm,
             "cohort": ("heldout-1", "heldout-2")[(block - 1) % 2]}
            for block in range(1, blocks + 1)
            for condition in (("ambient", "cpu25") if block % 2 else ("cpu25", "ambient"))
            for arm in (("B0", "I") if (block + (condition == "cpu25")) % 2 else ("I", "B0"))]


def host_snapshot(cpus):
    return {"governors": {str(cpu): measure.read_sysfs(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_governor", None)
                          for cpu in cpus},
            "power_profile": runtime.run_capture(["powerprofilesctl", "get"]), "ac": measure.ac_online(False)}


def prepare(out, blocks):
    guard()
    manifest = runtime.verify_build(BUILD)
    effective = runtime.resolve(options(), manifest)
    contract = runtime.configuration_contract(effective)
    require((contract["threads"], contract["batch_threads"]) == (4, 8) and
            len(contract["p_representatives"]) == len(contract["e_cores"]) == 4, "Invalid Intel 4/8 topology")
    require(9 in contract["cpus"] and sha(MODEL) == measure.P["model_sha256"], "CPU9 load or original model unavailable")
    b0 = verify_b0()
    # Keep the shared reference requests. AMD's generated new-1/new-2 raw fixture is absent here.
    fixtures = [f for f in read(measure.FIXTURES) if f["id"] in ("heldout-1", "heldout-2")]
    require(len(fixtures) == 2 and all(len(f["requests"]) == 8 for f in fixtures), "Reference workload unavailable")
    out.mkdir(parents=True, exist_ok=False)
    protocol = {"experiment": "intel-4-8-b0-i-unified-phase-fixed-v1", "study_kind": "exploratory",
                "amd_pressure_replication": "BLOCKED_LEGACY_PRESSURE_REQUIRES_5_6",
                "A": "NOT_AVAILABLE_EXACT_AMD_IDENTITY_MISSING", "blocks": blocks, "arms": ["B0", "I"],
                "server_cpus": effective["cpus"], "tokens_per_request": 128, "requests": 8,
                "cpu25": {**measure.P["cpu25"], "cpu": 9}, "portable": True,
                "model_sha256": sha(MODEL), "effective_I": contract,
                "workload_difference": "AMD reference heldout-1/2 reused; AMD measured new-1/2 fixtures NOT_AVAILABLE",
                "sampling": "temperature=0 seed=424242; shared payload_for/validate_body contract",
                "warmup": "one full 128-token cohort before one measured cohort; fresh server each visit"}
    save(out / "protocol.json", protocol)
    save(out / "schedule.json", schedule(blocks))
    save(out / "fixtures.json", fixtures)
    save(out / "effective.json", contract)
    save(out / "host-topology.json", effective["topology"])
    sources = [Path(__file__), Path(runtime.__file__), Path(measure.__file__), Path(placement_analysis.__file__),
               Path(measure.contention.__file__), Path(measure.contention.__file__).with_name("load.py"),
               WS / "tools/intel_experiment.py", runtime.SERVING / "runner.py"]
    for source in sources:
        target = out / "sources" / source.relative_to(WS)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    identity = {"head": runtime.run_capture(["git", "-C", str(WS), "rev-parse", "HEAD"]),
                "runtime_I": manifest, "runtime_B0": b0, "A": "NOT_AVAILABLE", "kernel": os.uname().release,
                "source_hashes": {str(p.relative_to(WS)): sha(p) for p in sources},
                "registration_hashes": {name: sha(out / name) for name in ("protocol.json", "schedule.json", "fixtures.json", "effective.json")},
                "host": host_snapshot(effective["cpus"])}
    save(out / "identity.json", identity)
    save(out / "build-manifest.json", {"I": manifest, "B0": b0})
    save(out / "summary.json", {"status": "PREPARED", "actual_visits": 0, "planned_visits": blocks * 4})


def loaded_b0(pid, identity, cpus):
    case = identity["runtime_B0"]
    executable = Path(f"/proc/{pid}/exe").resolve()
    require(executable == Path(case["binary"]), "Unexpected B0 executable")
    libraries = runner.loaded_libraries(pid)
    actual = {row["path"]: row.get("sha256") for row in libraries}
    actual[str(executable)] = sha(executable)
    require(all(actual.get(path) == digest for path, digest in case["artifacts"].items()), "Unsealed B0 DSO loaded")
    require(any(Path(p).name.startswith("libgomp.so") for p in actual), "B0 OpenMP unavailable")
    require(any(line.split(maxsplit=5)[-1] == str(MODEL) for line in Path(f"/proc/{pid}/maps").read_text().splitlines()), "B0 model mapping differs")
    workers = {}
    for task in Path(f"/proc/{pid}/task").iterdir():
        try:
            tid = int(task.name)
            workers[task.name] = {"cpus": sorted(os.sched_getaffinity(tid)), "scheduler": os.sched_getscheduler(tid)}
        except ProcessLookupError:
            continue
    require(workers and all(row == {"cpus": cpus, "scheduler": os.SCHED_OTHER} for row in workers.values()), "B0 worker policy/mask violation")
    return {"workers": workers, "loaded_libraries": libraries, "model": str(MODEL)}


@contextmanager
def measurement_lock():
    with (WS / "state/.measurement.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def baseline_visit(folder, spec, protocol, identity, fixture):
    cpus = protocol["server_cpus"]
    folder.mkdir(parents=True)
    port = runner.free_port()
    argv = ["taskset", "-c", ",".join(map(str, cpus)), identity["runtime_B0"]["binary"],
            "--model", str(MODEL), "--host", "127.0.0.1", "--port", str(port), "-ngl", "0",
            "--threads", "4", "--threads-batch", "8", "--threads-http", "8", "--ctx-size", "8192",
            "--parallel", "8", "--batch-size", "512", "--ubatch-size", "256", "--flash-attn", "on",
            "--no-ui", "--offline", "--perf", "--no-kv-unified", "--spec-type", "none"]
    env = clean_env() | {"LD_LIBRARY_PATH": str(Path(identity["runtime_B0"]["binary"]).parent), "OMP_NUM_THREADS": "8", "OMP_DYNAMIC": "FALSE"}
    save(folder / "launch.json", {"argv": argv, "environment": env, "model_sha256": protocol["model_sha256"], "build": identity["runtime_B0"]})
    server = runner.Server(argv, port, folder / "server.log", cleanup_timeout=15, env=env)
    with measurement_lock(), measure.observe(spec["condition"], {"cpus": cpus}, folder, protocol) as snapshot:
        try:
            server.start(120, CANCEL)
            pid = server.process.pid
            save(folder / "runtime.json", loaded_b0(pid, identity, cpus))
            for item, request in zip(fixture["items"], fixture["requests"]):
                ids = runner.json_request(port, "POST", "/tokenize", {"content": item["prompt"], "add_special": True})["tokens"]
                require(ids[:fixture["input_token_cap"]] == request["prompt"], "B0 tokenizer mismatch")
            row = {"fixture": fixture["id"], "payload": payload_for(fixture, 128)}
            for role in ("warmup", "measured"):
                guard()
                before = snapshot(pid)
                start = time.monotonic_ns()
                cpu_before = runner.cpu_seconds(pid)
                body = runner.json_request(port, "POST", "/completion", row["payload"], timeout=180)
                end = time.monotonic_ns()
                cpu = runner.cpu_seconds(pid) - cpu_before
                after = snapshot(pid)
                save(folder / f"{fixture['id']}-{role}-responses.json", body)
                replies = validate_body(body, fixture, 128)
                tokens = [r["tokens"] for r in replies]
                row[role] = {"tokens": tokens, "elapsed_s": (end-start)/1e9, "cpu_s": cpu,
                             "tokens_per_s": sum(map(len, tokens))/((end-start)/1e9),
                             "request_timings": [r["timings"] for r in replies],
                             "window": {"before": before, "http_start_ns": start, "http_end_ns": end, "after": after}}
                guard()
                save(folder / f"{fixture['id']}-{role}-runtime.json", loaded_b0(pid, identity, cpus))
            require(row["warmup"]["tokens"] == row["measured"]["tokens"], "B0 warmup output differs")
            save(folder / "cohorts.json", [row])
        finally:
            server.stop()
            save(folder / "cleanup.json", server.cleanup)
    require(server.cleanup["returncode"] == 0 and not server.cleanup["forced_leader_kill"] and not server.cleanup["live_group_members"], "B0 cleanup failed")
    save(folder / "summary.json", {"status": "COHORT_PASS", "scheduler": "SCHED_OTHER"})


def audit_pair(out, block, condition, protocol):
    fixture_id = ("heldout-1", "heldout-2")[(block - 1) % 2]
    fixture = next(f for f in read(out / "fixtures.json") if f["id"] == fixture_id)
    rows, metrics = {}, {}
    for arm in protocol["arms"]:
        folder = out / f"{condition}-{block:02}" / arm / "run"
        require(read(folder / "summary.json")["status"] == "COHORT_PASS", "Incomplete runtime visit")
        cleanup = read(folder / "cleanup.json")
        require(cleanup["returncode"] == 0 and not cleanup["forced_leader_kill"] and not cleanup["live_group_members"], "Runtime cleanup failed")
        row = read(folder / "cohorts.json")[0]
        require(row["fixture"] == fixture_id and row["payload"] == payload_for(fixture, 128), "Request identity differs")
        for role in ("warmup", "measured"):
            replies = validate_body(read(folder / f"{fixture_id}-{role}-responses.json"), fixture, 128)
            metric = placement_analysis.window_metrics(row[role], replies, condition, protocol)
            witness = read(folder / f"{fixture_id}-{role}-runtime.json")
            require(witness["workers"] and all(w == {"cpus": protocol["server_cpus"], "scheduler": 0}
                    for w in witness["workers"].values()), "Runtime worker mask/policy differs")
        require(row["warmup"]["tokens"] == row["measured"]["tokens"], "Warmup output differs")
        if condition == "cpu25":
            require(read(folder / "cpu25/cleanup.json")["status"] == "PASS", "Load cleanup failed")
        rows[arm], metrics[arm] = row, metric
    require(rows["B0"]["measured"]["tokens"] == rows["I"]["measured"]["tokens"], "B0/I generated token IDs differ")
    if condition == "cpu25":
        loads = [m["external_cores"] for m in metrics.values()]
        spec = protocol["cpu25"]
        require(min(loads) >= spec["min_cores"] and max(loads) <= spec["max_cores"] and
                max(loads)-min(loads) <= spec["max_within_block_spread"], "Measured external load violates contract")
    return {"block": block, "condition": condition, "cohort": fixture_id, "output_correctness": "PASS",
            "metrics": metrics, "I/B0_pct": 100*(metrics["I"]["tps"]/metrics["B0"]["tps"]-1)}


def describe(values):
    return {"mean": statistics.mean(values), "median": statistics.median(values),
            "stdev": statistics.stdev(values) if len(values)>1 else None,
            "min": min(values), "max": max(values), "n": len(values), "values": values}


def execute(out):
    guard()
    identity, protocol = read(out / "identity.json"), read(out / "protocol.json")
    require(read(out / "summary.json")["status"] == "PREPARED", "Never overwrite an attempted campaign")
    require(all(sha(out / n) == digest for n, digest in identity["registration_hashes"].items()) and
            all(sha(WS / n) == digest for n, digest in identity["source_hashes"].items()), "Frozen campaign changed")
    require(runtime.verify_build(BUILD) == identity["runtime_I"] and verify_b0() == identity["runtime_B0"] and
            sha(MODEL) == protocol["model_sha256"] and os.uname().release == identity["kernel"], "Build/model/kernel identity changed")
    require(read(out / "schedule.json") == schedule(protocol["blocks"]), "Frozen schedule changed")
    fixtures = {f["id"]: f for f in read(out / "fixtures.json")}
    completed, pairs = 0, []
    save(out / "summary.json", {"status": "RUNNING", "actual_visits": 0})
    try:
        for spec in read(out / "schedule.json"):
            guard()
            require(host_snapshot(protocol["server_cpus"]) == identity["host"], "Power/governor/AC setting changed")
            folder = out / f"{spec['condition']}-{spec['block']:02}" / spec["arm"] / "run"
            print(f"{completed+1}/{protocol['blocks']*4} {spec}", flush=True)
            save(folder.parent / "host-before.json", {"temperature_c": temperatures(), "host": host_snapshot(protocol["server_cpus"])})
            if spec["arm"] == "B0":
                baseline_visit(folder, spec, protocol, identity, fixtures[spec["cohort"]])
            else:
                runtime.main(["run", "--build-dir", str(BUILD), "--resources", "intel-4-8", "--profile", "unified-conservative",
                              "--policy", "phase-fixed", "--pool", "roles", "--transport", "state", "--state-log",
                              "--expected-configuration", str(out / "effective.json"), "--model", str(MODEL),
                              "--fixtures", spec["cohort"], "--tokens", "128", "--output", str(folder)],
                             cohort_monitor=lambda effective, output: measure.observe(spec["condition"], effective, output, protocol))
            completed += 1
            save(folder.parent / "host-after.json", {"temperature_c": temperatures(), "host": host_snapshot(protocol["server_cpus"])})
            require(host_snapshot(protocol["server_cpus"]) == identity["host"], "Power/governor/AC setting changed during visit")
            if completed % 2 == 0:
                pairs.append(audit_pair(out, spec["block"], spec["condition"], protocol))
                save(out / "audited-pairs.json", pairs)
            save(out / "summary.json", {"status": "RUNNING", "actual_visits": completed})
    except BaseException as error:
        save(out / "failure.json", {"error": repr(error), "visit": spec, "completed_visits": completed,
                                    "sched_ext": measure.scx.SCHED_EXT.read_text().strip()})
        save(out / "summary.json", {"status": "FAILED", "actual_visits": completed, "attempted_visits": completed+1})
        raise
    cells = {}
    for condition in ("ambient", "cpu25"):
        selected = [p for p in pairs if p["condition"] == condition]
        gains = [p["I/B0_pct"] for p in selected]
        cells[condition] = {"tps": {arm: describe([p["metrics"][arm]["tps"] for p in selected]) for arm in protocol["arms"]},
                            "paired_I/B0_pct": describe(gains) | {"wins": sum(v>0 for v in gains), "ties": sum(v==0 for v in gains), "losses": sum(v<0 for v in gains)},
                            "individual_blocks": selected}
    save(out / "results.json", {"status": "AUDITED", "visits": completed, "measured_http_cohorts": completed,
                               "output_correctness": "PASS", "A/B0": "NOT_AVAILABLE", "I/A": "NOT_AVAILABLE", "cells": cells})
    save(out / "summary.json", {"status": "AUDITED", "actual_visits": completed, "output_correctness": "PASS", "sched_ext": measure.scx.SCHED_EXT.read_text().strip()})


def main():
    parser = runtime.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "execute"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--blocks", type=int, choices=(2, 3), default=3)
    args = parser.parse_args()
    (prepare(args.out.resolve(), args.blocks) if args.mode == "prepare" else execute(args.out.resolve()))


if __name__ == "__main__":
    runtime.main_entry(main)
