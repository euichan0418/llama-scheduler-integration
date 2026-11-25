#!/usr/bin/env python3
"""Read back runtime evidence and record scoped cleanup without touching old campaigns."""
import json
import os
from pathlib import Path
import subprocess

import attribution as study
import report


def main():
    out, audit = report.RUN, report.AUDIT
    identity, protocol, results = (study.read(out / n) for n in ("identity.json", "protocol.json", "results.json"))
    study.require(results["status"] == "AUDITED" and results["visits"] == 12, "Runtime campaign incomplete")
    study.require(all(study.sha(study.WS / n) == digest for n, digest in identity["source_hashes"].items()), "Measurement source changed")
    study.require(study.runtime.verify_build(study.BUILD) == identity["runtime_I"] and study.verify_b0() == identity["runtime_B0"], "Runtime build changed")
    pairs = [study.audit_pair(out, block, condition, protocol) for block in range(1, 4) for condition in ("ambient", "cpu25")]
    for condition, cell in results["cells"].items():
        actual = sorted([p for p in pairs if p["condition"] == condition], key=lambda p: p["block"])
        study.require(actual == cell["individual_blocks"], "Raw paired result differs from published metrics")
    load_records, visit_records = [], []
    for spec in study.read(out / "schedule.json"):
        folder = out / f"{spec['condition']}-{spec['block']:02}" / spec["arm"] / "run"
        launch = study.read(folder / "launch.json")
        argv = launch["argv"]
        for flag, value in (("--threads", 4), ("--threads-batch", 8), ("--threads-http", 8), ("--parallel", 8)):
            study.require(argv[argv.index(flag)+1] == str(value), "Server CLI mismatch")
        fixture = next(f for f in study.read(out / "fixtures.json") if f["id"] == spec["cohort"])
        row = study.read(folder / "cohorts.json")[0]
        if spec["arm"] == "I":
            effective = study.read(folder / "effective.json")
            study.runtime.validate_configuration(effective, protocol["effective_I"])
            study.runtime.verify_effective((folder / "server.log").read_text(), effective)
            expected_dso = {name: digest for name, digest in identity["runtime_I"]["artifacts"].items() if name != "llama-server"}
        else:
            expected_dso = {Path(name).name: digest for name, digest in identity["runtime_B0"]["artifacts"].items() if Path(name).name != "llama-server"}
        for role in ("warmup", "measured"):
            witness = study.read(folder / f"{spec['cohort']}-{role}-runtime.json")
            actual_dso = {Path(r["path"]).name: r["sha256"] for r in witness["loaded_libraries"]
                          if Path(r["path"]).name.startswith(("libggml", "libllama", "libmtmd"))}
            study.require(actual_dso == expected_dso, "Loaded project DSO mismatch")
            replies = study.validate_body(study.read(folder / f"{spec['cohort']}-{role}-responses.json"), fixture, 128)
            metric = study.placement_analysis.window_metrics(row[role], replies, spec["condition"], protocol)
            if spec["condition"] == "cpu25":
                load_records.append({"visit": spec, "role": role, "cpu": 9, "type": "E", "measured_cores": metric["external_cores"]})
        visit_records.append({"visit": spec, "status": "PASS", "requests": 8, "generated_tokens": 1024,
                              "cleanup": study.read(folder / "cleanup.json")})
    study.save(out / "reaudit.json", {"status": "PASS", "visits": visit_records, "paired_token_correctness": "PASS"})
    low, high = protocol["cpu25"]["min_cores"], protocol["cpu25"]["max_cores"]
    load_ok = all(low <= r["measured_cores"] <= high for r in load_records)
    study.save(out / "load-verification.json", {"status": "PASS" if load_ok else "FAIL", "records": load_records,
               "min_cores": min(r["measured_cores"] for r in load_records), "max_cores": max(r["measured_cores"] for r in load_records)})
    study.require(load_ok, "External load failed final readback")
    before = study.read(audit / "preserved-campaign-sha256.json")
    after = {str(p.relative_to(report.OLD)): study.sha(p) for p in report.OLD.rglob("*") if p.is_file()}
    study.require(before == after, "Historical Intel evidence changed")
    study.save(audit / "preservation-check.json", {"status": "PASS", "files": len(before), "modified": [], "added": [], "deleted": []})
    live = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            exe = (proc / "exe").resolve(strict=True)
            args = (proc / "cmdline").read_bytes().decode(errors="replace").split("\0")
            is_binary = exe.name in ("llama-server", "loader", "llama_scx_simple", "llama_scx_child") and exe.is_relative_to(study.WS.parent)
            is_load = any(a.endswith("/load.py") and a.startswith(str(study.WS)) for a in args)
            if is_binary or is_load:
                live.append({"pid": int(proc.name), "exe": str(exe), "argv": args})
        except (OSError, ProcessLookupError):
            continue
    bpf = subprocess.run(["bpftool", "-j", "link", "show"], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    state = study.measure.scx.SCHED_EXT.read_text().strip()
    no_links = bpf.returncode == 0 and json.loads(bpf.stdout) == []
    cleanup = {"status": "PASS" if no_links else "PARTIAL", "scope": "owned user processes in this repository; no scheduler loaded by agent",
               "NO_STALE_SERVER_PROCESS": "PASS" if not any(Path(p["exe"]).name == "llama-server" for p in live) else "FAIL",
               "NO_STALE_LOAD_GENERATOR": "PASS" if not any(any(a.endswith('/load.py') for a in p['argv']) for p in live) else "FAIL",
               "NO_STALE_SCHEDULER_PROCESS": "PASS" if not live else "FAIL",
               "NO_STALE_BPF_LINK": "PASS" if no_links else "NOT_VERIFIED",
               "SCHED_EXT_DISABLED": "PASS" if state == "disabled" else "FAIL", "sched_ext": state, "live_processes": live,
               "bpf_link_query": {"argv": ["bpftool", "-j", "link", "show"], "returncode": bpf.returncode, "stdout": bpf.stdout, "stderr": bpf.stderr},
               "visit_cleanups": len(visit_records), "original_evidence_preservation": "PASS"}
    if live or state != "disabled":
        cleanup["status"] = "FAIL"
    study.save(audit / "final-cleanup.json", cleanup)
    study.save(out / "cleanup.json", cleanup)
    study.require(not live and state == "disabled", "Unexpected live processes or sched_ext state; no automatic system cleanup attempted")
    report.main()
    print(json.dumps({"raw_reaudit": "PASS", "preserved_files": len(before), "cleanup": cleanup["status"]}))


if __name__ == "__main__":
    main()
