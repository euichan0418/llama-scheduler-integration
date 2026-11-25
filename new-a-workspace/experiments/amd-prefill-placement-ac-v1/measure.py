#!/usr/bin/env python3
"""고정 CPU 범위에서 Linux, neutral, prefill-pcore의 생성 처리율을 비교합니다."""
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
WS = HERE.parents[1]
STATE = WS / "state/integration-v2"
sys.path[:0] = [str(WS / "tools/integration_v2"), str(WS / "experiments/a-component-scheduler-replication-v1/code")]
import runtime
import contention
import scx
from cli_ko import ArgumentParser, main_entry
from intel_experiment import FIXTURES, read, require, save, sha, text as read_sysfs

P = read(HERE / "protocol.json")
BUILD = STATE / "builds/prefill-pcore-openmp-v1"
BUNDLE = STATE / "prefill-pcore-scheduler-v2"
MODEL = WS.parents[1] / "model.gguf"


def ac_online(required, root=Path("/sys/class/power_supply")):
    readings = []
    for supply in root.glob("*"):
        try:
            if (supply / "type").read_text().strip() == "Battery":
                continue
            readings.append(int((supply / "online").read_text().strip()))
        except (OSError, ValueError):
            continue
    value = int(any(readings)) if readings else None
    if required:
        require(value == 1, "원래 AMD AC 재현 프로토콜에는 연결된 외부 전원이 필요합니다.")
    return value


def portable_protocol(build, resources="auto", blocks=6, load_cpu=None):
    command = [sys.executable, "-B", str(Path(runtime.__file__)), "doctor",
               "--build-dir", str(build), "--resources", resources, "--reserve-controller", "--profile", P["profile"],
               "--pool", P["pool"], "--transport", P["transport"]]
    effective = json.loads(subprocess.check_output(command, text=True))["effective"]
    cpus = effective["cpus"]
    topology = effective["topology"]["summary"]
    load_cpu = cpus[-1] if load_cpu is None else load_cpu
    require(load_cpu in cpus, "외부 부하 CPU는 선택된 서버 CPU 범위 안에 있어야 합니다.")
    require(blocks in (2, 3, 6), "사전 정의된 2/3-block 탐색 또는 6-block 프로토콜을 선택하세요.")
    orders = P["arm_orders"] if blocks == 6 else [
        ["linux", "neutral", "prefill-pcore"], ["neutral", "prefill-pcore", "linux"],
        ["prefill-pcore", "linux", "neutral"]][:blocks]
    return {**P, "portable": True, "device": topology["cpu_model"], "server_cpus": cpus,
            "requested_resources": resources, "expected_configuration": runtime.configuration_contract(effective),
            "threads": effective["threads"], "batch_threads": effective["batch_threads"],
            "threads_http": effective["threads_http"], "parallel": 8,
            "blocks_per_condition": blocks, "arm_orders": orders,
            "study_kind": "exploratory" if blocks < 6 else "six-block",
            "resources": effective["resources"], "policy": effective["policy"],
            "cpu25": {**P["cpu25"], "cpu": load_cpu}, "power": "전원은 기록만 하며 센서가 없는 데스크톱도 실행합니다.",
            "scope": "현재 장비의 단일 캠페인. 장비 간 직접 성능 비교에는 별도 통제가 필요합니다."}


def schedule(protocol=P):
    for index, order in enumerate(protocol["arm_orders"]):
        conditions = protocol["conditions"] if index % 2 == 0 else protocol["conditions"][::-1]
        for condition in conditions:
            for arm in (order if condition == "ambient" else order[::-1]):
                yield {"block": index + 1, "condition": condition, "arm": arm, "cohort": protocol["cohorts"][index % 2]}


def validate_protocol(protocol):
    if not protocol.get("portable"):
        require(protocol == P, "기존 AMD 프로토콜이 변경됐습니다.")
        return
    host_keys = {"device", "server_cpus", "resources", "policy", "power", "scope", "cpu25"}
    if "expected_configuration" in protocol:
        host_keys |= {"blocks_per_condition", "arm_orders"}
        count = protocol["blocks_per_condition"]
        expected_orders = P["arm_orders"] if count == 6 else [
            ["linux", "neutral", "prefill-pcore"], ["neutral", "prefill-pcore", "linux"],
            ["prefill-pcore", "linux", "neutral"]][:count]
        require(count in (2, 3, 6) and protocol["arm_orders"] == expected_orders, "등록된 균형 순서가 다릅니다.")
        contract = protocol["expected_configuration"]
        counts = {"intel-4-8": (4, 8), "intel-fixed6": (5, 6), "amd-5-6": (5, 6)}
        require(contract["resources"] not in counts or
                (contract["threads"], contract["batch_threads"]) == counts[contract["resources"]], "resource profile의 스레드 계약이 다릅니다.")
        if contract["resources"] == "intel-4-8":
            require(len(contract["p_representatives"]) == len(contract["e_cores"]) == 4 and
                    len(contract["cpus"]) == len({tuple(c) for c in contract["physical_cores"]}) == 8,
                    "intel-4-8의 P/E 물리 코어 구성이 다릅니다.")
        if contract["resources"] == "intel-hybrid-auto":
            selected = contract["resource_selection"]
            require(contract["threads"] == selected["physical_p_cores"] == len(contract["p_representatives"]) and
                    contract["batch_threads"] == selected["logical_processors"] // 2 == len(contract["cpus"]) and
                    len(contract["e_cores"]) == contract["batch_threads"] - contract["threads"] and
                    len({tuple(c) for c in contract["physical_cores"]}) == len(contract["cpus"]),
                    "자동 Hybrid resource의 논리/물리 코어 및 스레드 계약이 다릅니다.")
        require(contract["cpus"] == protocol["server_cpus"] and all(contract[k] == protocol[k] for k in
                ("resources", "policy", "profile", "pool", "transport", "threads", "batch_threads", "threads_http", "parallel")),
                "프로토콜과 effective contract가 다릅니다.")
        require(protocol["requested_resources"] in ("auto", protocol["resources"]), "요청 resource가 대체됐습니다.")
        require(protocol["cpu25"]["cpu"] in contract["cpus"], "외부 부하 CPU가 선택 범위 밖입니다.")
    else:
        require(protocol["cpu25"]["cpu"] == protocol["server_cpus"][-1], "과거 portable 부하 CPU가 다릅니다.")
    require(all(protocol[k] == v for k, v in P.items() if k not in host_keys) and
            {k: v for k, v in protocol["cpu25"].items() if k != "cpu"} == {k: v for k, v in P["cpu25"].items() if k != "cpu"},
            "동결된 workload 또는 부하 검증 기준이 다릅니다.")


def thread_counts(pid):
    result = {}
    for task in Path(f"/proc/{pid}/task").iterdir():
        try:
            start = task.joinpath("stat").read_text().rsplit(")", 1)[1].split()[19]
            sched = task.joinpath("sched").read_text()
        except (FileNotFoundError, ProcessLookupError):
            continue
        fields = dict(re.findall(r"^(se\.nr_migrations|nr_switches)\s*:\s*(\d+)\s*$", sched, re.M))
        if len(fields) != 2:
            return {}
        result[f"{task.name}/{start}"] = [int(fields["se.nr_migrations"]), int(fields["nr_switches"])]
    return result


@contextmanager
def observe(condition, effective, output, protocol):
    require(effective["cpus"] == protocol["server_cpus"], "실제 CPU 범위가 사전 등록과 다릅니다.")
    load = contention.ControlledLoad(output / "cpu25", protocol["cpu25"]["cpu"]) if condition == "cpu25" else nullcontext(None)
    with load as active:
        def snapshot(pid):
            ac = ac_online(not protocol.get("portable"))
            tasks = thread_counts(pid)
            begin = time.monotonic_ns()
            external = active.snapshot() if active else None
            end = time.monotonic_ns()
            return {"ac": ac, "threads": tasks, "load": external, "load_clock_ns": (begin + end) // 2}
        yield snapshot


def visit(folder, spec, protocol, build, bundle, model):
    require(os.geteuid() != 0 and os.sched_getscheduler(0) == os.SCHED_OTHER, "일반 계정·Linux 기본 정책으로 제어 프로그램을 실행하세요.")
    ac_online(not protocol.get("portable"))
    identity = read(folder.parents[1] / "identity.json")
    require(all(read_sysfs(f"/sys/devices/system/cpu/cpu{c}/cpufreq/scaling_governor", None) == governor
                for c, governor in identity["governors"].items()), "사전 등록 이후 CPU governor가 변경됐습니다.")
    common = ["--build-dir", str(build), "--resources", protocol["resources"], "--reserve-controller", "--profile", protocol["profile"],
              "--policy", protocol["policy"], "--pool", protocol["pool"], "--transport", protocol["transport"]]
    if "expected_configuration" in protocol:
        common += ["--expected-configuration", str(folder.parents[1] / "effective.json")]
    # Resolve and compare before preparing or loading any scheduler.
    runtime.main(["doctor", *common])
    run = ["run", *common, "--model", str(model), "--output", str(folder / "run"),
           "--fixtures", spec["cohort"], protocol["secondary_fixture"], "--tokens", str(protocol["tokens_per_request"])]
    loader = None
    if spec["arm"] != "linux":
        cp = folder / "checkpoint"
        runtime.main(["prepare-scx", *common, "--scheduler-build", str(bundle),
                      "--variant", protocol["kernel_instrumentation"], "--scheduler-policy", spec["arm"],
                      "--owner-pid", str(os.getpid()), "--output", str(cp)])
        # prepare-scx emits the same bounded loader command used in the FULL smoke.
        # Its owner is this visit process. Owner exit also tears down an unregistered loader.
        loader = subprocess.Popen(["bash", str(cp / "load.sh")], stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + 30
        log = cp / "loader.log"
        while not log.is_file() or "waiting for selected child" not in log.read_text(errors="replace"):
            require(loader.poll() is None and time.monotonic() < deadline, f"loader가 준비되지 않았습니다. 로그를 확인하세요: {log}")
            time.sleep(.1)
        run += ["--scx-checkpoint", str(cp)]
    runtime.main(run, cohort_monitor=lambda effective, output: observe(spec["condition"], effective, output, protocol))
    if loader:
        require(loader.wait(timeout=10) == 0, "선택된 자식의 loader가 실패했습니다.")
    ac_online(not protocol.get("portable"))
    require(scx.SCHED_EXT.read_text().strip() == "disabled", "실행 후 커널 스케줄러가 분리되지 않았습니다.")


def campaign(out, portable, build, scheduler_build, model, resources="auto", blocks=6, load_cpu=None, plan_only=False):
    require(os.geteuid() != 0 and scx.SCHED_EXT.read_text().strip() == "disabled", "일반 계정에서 기존 커널 스케줄러를 정리한 후 실행하세요.")
    require(portable or (resources == "auto" and blocks == 6 and load_cpu is None),
            "자원·블록·부하 CPU override에는 --portable이 필요합니다.")
    protocol = portable_protocol(build, resources, blocks, load_cpu) if portable else P
    validate_protocol(protocol)
    ac_online(not portable)
    out.mkdir(parents=True, exist_ok=False)
    manifest = runtime.verify_build(build)
    bundle = scx.verify_bundle(scheduler_build)
    require(sha(model) == protocol["model_sha256"], "원본 모델의 SHA-256과 일치하지 않습니다.")
    require(portable or protocol["device"] in Path("/proc/cpuinfo").read_text(), "원본 재현 모드는 지정된 AMD 장비 전용입니다. 다른 장비는 --portable을 사용하세요.")
    rows = list(schedule(protocol))
    save(out / "protocol.json", protocol)
    save(out / "schedule.json", rows)
    save(out / "host-topology.json", runtime.detect(None)[0])
    if "expected_configuration" in protocol:
        save(out / "effective.json", protocol["expected_configuration"])
    sources = [HERE / "protocol.json", Path(__file__), HERE / "analyze.py", Path(runtime.__file__), Path(scx.__file__),
               Path(contention.__file__), Path(contention.__file__).with_name("load.py"), FIXTURES]
    source_dir = out / "sources"
    for path in sources:
        target = source_dir / path.relative_to(WS)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    save(out / "identity.json", {"kernel": platform.release(), "model_sha256": protocol["model_sha256"],
         "harness_head": runtime.run_capture(["git", "-C", str(WS), "rev-parse", "HEAD"]),
         "harness_worktree_diff_sha256": hashlib.sha256(subprocess.check_output(["git", "-C", str(WS), "diff", "HEAD"])).hexdigest(),
         "registration_hashes": {name: sha(out / name) for name in ("protocol.json", "schedule.json") +
                                 (("effective.json",) if "expected_configuration" in protocol else ())},
         "ac": ac_online(not portable), "runtime": manifest, "scheduler": bundle["artifacts"],
         "kernel_btf_sha256": bundle["btf_sha256"], "source_hashes": {str(p.relative_to(WS)): sha(p) for p in sources},
         "governors": {str(c): read_sysfs(f"/sys/devices/system/cpu/cpu{c}/cpufreq/scaling_governor", None)
                       for c in protocol["server_cpus"]}})
    save(out / "execution-paths.json", {"build": str(build), "scheduler_build": str(scheduler_build), "model": str(model)})
    save(out / "preflight.json", {"requested_resources": protocol.get("requested_resources", protocol["resources"]),
         "resolved": protocol.get("expected_configuration"), "model_sha256": sha(model), "runtime": manifest,
         "external_load": protocol["cpu25"], "scheduler_objects": {arm: bundle["artifacts"][f"lite/{arm}/full_object.bpf.o"]
         for arm in ("neutral", "prefill-pcore")}, "requested_threads": {"compute": protocol.get("threads", 5), "batch": protocol.get("batch_threads", 6)}})
    print(json.dumps(read(out / "preflight.json"), ensure_ascii=False, indent=2), flush=True)
    save(out / "build-manifest.json", manifest)
    save(out / "summary.json", {"status": "PREPARED_KERNEL_NOT_RUN", "planned_visits": len(rows), "actual_visits": 0})
    if plan_only:
        print(f"커널 로드 체크포인트. 수동 실행: {sys.executable} -B {Path(__file__).resolve()} execute {out}", flush=True)
        return
    execute(out)


def execute(out):
    require(os.geteuid() != 0 and scx.SCHED_EXT.read_text().strip() == "disabled", "일반 계정과 sched_ext disabled가 필요합니다.")
    require(read(out / "summary.json")["status"] == "PREPARED_KERNEL_NOT_RUN", "실행했거나 실패한 캠페인을 덮어쓸 수 없습니다.")
    paths, identity, protocol = (read(out / name) for name in ("execution-paths.json", "identity.json", "protocol.json"))
    validate_protocol(protocol)
    require(all(sha(out / name) == digest for name, digest in identity["registration_hashes"].items()), "사전 등록 파일이 변경됐습니다.")
    build, scheduler_build, model = (Path(paths[key]) for key in ("build", "scheduler_build", "model"))
    require(runtime.verify_build(build) == identity["runtime"] and sha(model) == identity["model_sha256"], "runtime/model identity가 변경됐습니다.")
    require(scx.verify_bundle(scheduler_build)["artifacts"] == identity["scheduler"] and platform.release() == identity["kernel"],
            "scheduler 또는 커널 identity가 변경됐습니다.")
    require(all(sha(WS / name) == digest for name, digest in identity["source_hashes"].items()), "동결된 harness 소스가 변경됐습니다. 새 캠페인이 필요합니다.")
    rows = list(schedule(protocol))
    require(read(out / "schedule.json") == rows, "동결된 실행 순서가 변경됐습니다.")
    require("expected_configuration" not in protocol or read(out / "effective.json") == protocol["expected_configuration"], "effective contract가 변경됐습니다.")
    save(out / "summary.json", {"status": "RUNNING", "planned_visits": len(rows), "actual_visits": 0})
    for index, spec in enumerate(rows, 1):
        folder = out / f"{spec['condition']}-{spec['block']:02}" / spec["arm"]
        folder.mkdir(parents=True)
        print(f"{index}/{len(rows)} {spec['condition']} block {spec['block']} {spec['arm']}", flush=True)
        log_path = folder / "visit.log"
        command = [sys.executable, "-B", str(Path(__file__).resolve()), "visit", str(folder),
                   "--build-dir", str(build), "--scheduler-build", str(scheduler_build),
                   "--model", str(model), "--spec", json.dumps(spec)]
        try:
            with log_path.open("x") as log:
                code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=310).returncode
        except subprocess.TimeoutExpired:
            code = 124
        if code:
            deadline = time.monotonic() + 20
            while scx.SCHED_EXT.read_text().strip() != "disabled" and time.monotonic() < deadline:
                time.sleep(.2)
            save(out / "failure.json", {"visit": spec, "returncode": code,
                 "sched_ext": scx.SCHED_EXT.read_text().strip(), "log": str(log_path)})
            save(out / "summary.json", {"status": "FAILED", "attempted_visits": index, "completed_visits": index - 1})
            raise RuntimeError(f"실험 실행이 실패했습니다. 로그를 확인하세요: {log_path}")
    save(out / "summary.json", {"status": "MEASURED_REQUIRES_AUDIT", "actual_visits": len(rows)})
    print("모든 실행을 기록했습니다.", flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "visit", "execute"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--portable", action="store_true", help="현재 장비에서 허용된 CPU를 자동 선택합니다.")
    parser.add_argument("--build-dir", type=Path, default=BUILD)
    parser.add_argument("--scheduler-build", type=Path, default=BUNDLE)
    parser.add_argument("--model", type=Path, default=MODEL)
    parser.add_argument("--spec")
    parser.add_argument("--resources", choices=("auto", "intel-4-8", "intel-fixed6", "intel-hybrid-auto", "amd-5-6"), default="auto")
    parser.add_argument("--blocks", type=int, choices=(2, 3, 6), default=6)
    parser.add_argument("--load-cpu", type=int)
    parser.add_argument("--plan-only", action="store_true", help="사전 등록만 수행하고 커널 로드 전에 중단합니다.")
    args = parser.parse_args()
    out = args.out.resolve()
    paths = [path.resolve() for path in (args.build_dir, args.scheduler_build, args.model)]
    if args.mode == "run":
        campaign(out, args.portable, *paths, args.resources, args.blocks, args.load_cpu, args.plan_only)
    elif args.mode == "execute":
        execute(out)
    else:
        spec = json.loads(args.spec)
        protocol = read(out.parents[1] / "protocol.json")
        require(spec in list(schedule(protocol)), "사전 등록되지 않은 실행입니다.")
        visit(out, spec, protocol, *paths)


if __name__ == "__main__":
    main_entry(main)
