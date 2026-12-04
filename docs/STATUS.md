## 2026-11-25: independent private publication preparation

Target changed to independent Private repository euichan0418/llama-scheduler-integration,
branch feature/intel-hybrid-auto. No fork, PR or write to codinghuman0 was requested
or performed. origin remains https://github.com/codinghuman0/llama-scheduler.git;
new personal remote is https://github.com/euichan0418/llama-scheduler-integration.git.
Remote integration-v2 equals local base 2050ff940a38177405f0b00f858349a39209c65a;
fetch/rev-list reports 0 ahead/0 behind. Local integration-v2 ref is unchanged.
A feature branch was created while preserving all working changes and Git history.

Completed scheduler campaign results.json is AUDITED: 18 visits/36 cohorts.
Read-only raw re-audit PASS for all 18 new and 36 old visits, and all 6 B0/I pairs.
The earlier manual-checkpoint report was superseded by the final 18-visit report;
its original bytes and the pre-publication working diff remain in local publication
state/before. No raw campaign file was edited. A 75 KiB portable numeric summary
records audited metrics, identities, aggregate activation and local raw paths/hashes.
README preserves original text and credits, while adding Korean setup/results.
Final report generator reads the portable summary, so it runs without raw logs.

New 4/8 mean paired N/L: -5.30%, -10.00%, -0.23%, -17.43%;
P/L: -7.07%, -20.52%, -11.92%, -25.16%;
P/N: -2.53%, -11.58%, -10.91%, -9.54%
(order ambient-eight, ambient-single, cpu25-eight, cpu25-single).
Resource validation PASS does not mean scheduler superiority. Old/new power,
frequency metadata, policy and P/E ratio differ, so no resource-only causality.
B0/I alternative-profile paired gains remain +8.31% ambient/+9.77% cpu25, n=3;
A/pressure replication and confirmatory claims remain unavailable.

Pre-commit checks: canonical build/reuse PASS; make -j2 and make check PASS
(2 expected dependency skips); runtime.py test 101 PASS; attribution audit test
PASS; bash -n and git diff --check PASS. No inference or kernel load in this task.
Public original GPL-2.0 and embedded MIT notices/attribution remain unchanged.
Existing Git history contains generated source but no model/credential filenames
found by the history filename check. Only an explicit text/source/summary allowlist
will be staged; ignored state/build/model/cache files remain local.

Authentication blocker: GitHub connector identifies euichan0418, but exposes no
repository-create operation. Provider search found the already connected GitHub
plugin only. Local gh, GH_TOKEN/GITHUB_TOKEN, gh config and Git credential lookup
are unavailable. Target repository lookup returned 404 (absent or inaccessible).
Repository creation permission, Private visibility, push and collaborator access
are therefore NOT_VERIFIED. The user was asked to create an empty Private target
and configure local Git authentication without sending credentials in chat.
Next milestone: after local commit, create/verify Private repository, push only
personal feature branch, and verify sharing access. No upstream push or PR.

## 2026-11-25: topology-based Intel Hybrid automatic resources

Implemented `intel-hybrid-auto`: compute = available physical P cores, batch =
available online/allowed logical CPUs // 2. Select all P physical representatives
and only the required additional E physical cores through the existing checked
compact-cache selector. No CPU-model or CPU-ID constant determines the result.
`auto` selects this profile only for verified Intel Hybrid topology. AMD auto,
AMD 5/6, ordinary Intel fallback, explicit intel-4-8 and intel-fixed6 remain
compatible. Explicit profiles are never replaced by auto. HTTP/parallel stay 8/8.
New default Intel Hybrid policy is existing phase-fixed; legacy fixed6/pressure
contracts, adaptive tuning requirements and scheduler preparation guards remain.
Partial SMT/offline/cpuset configurations use actual usable logical counts and
must fit all available P representatives plus distinct E cores. Invalid topology,
insufficient envelope, stale mask, incompatible policy or CPU quota fails closed.

Validation: canonical OpenMP `runtime.py build --reuse ... --backend openmp
--markers state-only --jobs 2` PASS (sealed build 246eb832…; C/C++ sources unchanged);
`make -j2` PASS; `make check` PASS with 2 existing dependency skips;
`runtime.py test` PASS: 53 topology + 22 serving + 24 integration + 2 portable
= 101 tests. Launch test initially missed threading import; fixed before final
full suite. Fake launch test starts no server and checks 6/10/8/parallel8;
worker mask/policy mismatch tests and Neutral/Prefill-Pcore encoding checks PASS.
Synthetic 4P+8E, 6P+8E, 8P+8E, 8P+16E give 4/8, 6/10, 8/12, 8/16 respectively.
AMD explicit/auto/research-pressure, AMD quota/controller and Intel manual
regressions PASS. No scheduler or userspace optimization algorithm changed.

Actual i5-1240P doctor: 16 logical, 4 physical P, 8 E -> 4/8, selected CPU
0,2,4,6,8,9,10,11, HTTP/parallel 8/8, phase-fixed/roles/state/OpenMP. Auto and
explicit intel-hybrid-auto effective settings match (excluding run ID), and
thread/mask/policy settings match intel-4-8. intel-fixed6 remains 5/6. Discovery
restricted to 1,3,5,7,8-15 gives 12 logical -> 4/6, affinity 1,3,5,7,8,9.
Actual doctor with --policy fixed6 rejects 4/8 as expected, exit 1.

Evidence: `new-a-workspace/state/integration-v2/intel-hybrid-auto-validation-20261125/`.
Before edits, all 1,456 files of the existing Intel 36-visit, 18-visit and B0/I
campaigns were hashed; final comparison PASS, no files changed/added/deleted.
Prior unrelated uncommitted files and the Intel performance report are unchanged.
No new performance visit, model inference or kernel load. sched_ext disabled.
Live new-auto worker verification and new-kernel activation NOT_RUN by scope.
No commit, reset, clean, system setting change, sudo or algorithm modification.

Usage and full rules: `new-a-workspace/docs/INTEL_HYBRID_AUTO.ko.md`.
Next milestone: on each real Intel topology, separately validate actual auto
worker teams/output correctness and kernel policy activation before any matched
performance study. Half-logical is a configuration rule, not a performance claim.

## 2026-11-25: Intel 4/8 Linux attribution and final evidence

Independent alternative-profile campaign completed: 3 blocks x 2 loads x 2 arms
= 12 visits, 12 measured cohorts (8 requests x 128 tokens), plus 12 full warmups.
B0 revision 7a2db1a0cf38e5f4eb278a58c3903d295258d0ea; I sealed revision
2050ff940a38177405f0b00f858349a39209c65a, build 246eb832… . Exact historical A
remains NOT_AVAILABLE. No runtime binary or scheduling algorithm was changed.
Profile identity: intel-4-8-b0-i-unified-phase-fixed-v1, unified-conservative /
phase-fixed / roles / state / mixed off. This is NOT a replication of AMD's
integrated-runtime-research / pressure; that legacy policy rejects 4/8.
AMD measured new-1/new-2 fixtures were unavailable, so shared heldout-1/2
reference requests were frozen before measurement. Governor powersave, power
profile performance and AC remained unchanged at all recorded visit endpoints.
Temperature is NOT_VERIFIED: the existing temperatures() function returns {}.

Results (tokens/s arithmetic means; percent is mean of paired block ratios):
ambient B0 36.299, I 39.051, paired +8.310%, median +2.143%, n=3, W/T/L 2/0/1;
cpu25 B0 34.350, I 37.710, paired +9.772%, median +5.233%, n=3, W/T/L 3/0/0.
Variation is large (paired SD 12.963 / 9.823 percentage points); no confirmatory
or full-pressure-profile superiority claim. Exact token IDs/counts, requests,
sampling, no-cache, CLI, loaded DSOs, masks/policies, load and cleanup re-audit
PASS for all 12 visits. External load warmup/measured range 0.250817–0.251948 core,
always CPU9(E), same target as previous Intel 5/6. Model hash matches the frozen
original. Existing Intel 828 evidence files are byte-identical, with no additions
or deletions. Existing 36 Intel raw visits also passed separate readback audit.

Commands: attribution.py prepare <new-dir> --blocks 3; attribution.py execute
<same-dir>; finalize.py (raw re-audit, preservation, scoped process cleanup,
BPF inventory attempt and report). Full commands are in the report. No sudo,
BPF load or scheduler switching was executed. Final owned server/load/scheduler
process scan is empty and sched_ext is disabled. BPF link enumeration returns
Operation not permitted without privileges, so FINAL_CLEANUP=PARTIAL, not PASS.

Phase 2 remains BLOCKED at its manual checkpoint, 0/18 scheduler visits run.
Cross-platform analysis is PARTIAL: old AMD/Intel normalized paired data and new
alternative-profile runtime data are kept separate; no pooled confidence interval.
All six root-cause hypotheses remain non-causal classifications. No minimal
neutral, ablation or new optimization was implemented. No commit was created.

Report: `INTEL_4_8_INTEGRATION_VALIDATION_REPORT.md`.
Raw runtime: `new-a-workspace/state/integration-v2/intel-4-8-runtime-attribution-20261125/`.
Audit/cleanup: `new-a-workspace/state/integration-v2/intel-4-8-audit-20261125/`.
Next milestone: operator manually executes the frozen Phase 2 plan below, then
runs analyze.py. Resolve pressure compatibility and exact A provenance in a
separate follow-up before claiming AMD-equivalent Intel runtime attribution.

## 2026-11-25: Intel 4/8 Phase 1 and Phase 2 checkpoint

Explicit `--resources`, `--blocks`, `--load-cpu`, `--plan-only` now propagate through
placement. `--local` runs the selected integration-v2 worktree without Git sync.
A frozen effective contract is checked before each scheduler preparation/run;
CLI, worker masks/policies and startup reports retain their existing guards.
No scheduling algorithm or runtime C/C++ source changed.
Commands/results: canonical `runtime.py build --reuse ... --backend openmp
--markers state-only --jobs 2` PASS; `make -j2` and `make check` PASS (2 expected
missing-dependency skips); `runtime.py test` PASS, 92 model-free tests. The first
portable mock failure was corrected by supplying the new complete contract.
Top-level `bash scripts/run-cpu-experiment.sh placement --local --resources
intel-4-8 --blocks 3 --load-cpu 9 --plan-only` PASS. Frozen plan:
`new-a-workspace/state/integration-v2/prefill-smoke-placement.I5X4xedq/campaign/`.
18 visits/36 cohorts planned; actual scheduler comparison visits: 0.
One independent Linux validation visit (64 tokens, heldout-1 + single-short)
PASS: actual generation=4/batch=8, roles/state, workers, token equality,
state transitions, graceful cleanup. Evidence:
`new-a-workspace/state/integration-v2/intel-4-8-linux-validation-20261125/`.
The old Intel 36 raw visits re-audit PASS, saved outside the old campaign.

Phase 2 is BLOCKED at the AGENTS.md manual kernel-load checkpoint. Exact operator
command (do not run under the agent):
`python3 -B new-a-workspace/experiments/amd-prefill-placement-ac-v1/measure.py execute new-a-workspace/state/integration-v2/prefill-smoke-placement.I5X4xedq/campaign`.
Then analyze the same campaign with `analyze.py`. This executes only selected
children using the existing partial-switch loader and retains verifier/exit logs.

Known limits: fixed6 and pressure reject 4/8 by both Python and C++ contracts.
4/8 phase-fixed is valid but changes runtime policy as well as resources.
Current governor powersave differs from old performance (power profile remains
performance, AC online). No power setting was changed. Exact AMD A identity is
absent; local reconstructed A cannot be labeled as that A.
Next milestone: independent B0/I Linux-only 128-token exploratory campaign under
an explicitly different unified-conservative/phase-fixed experiment identity.
AMD pressure-profile Intel 4/8 replication remains BLOCKED; no silent fallback.

## 2026-11-25: Intel 4/8 Phase 0 audit

Repository: `integration-v2` at `2050ff940a38177405f0b00f858349a39209c65a`; initially clean.
Read-only commands: `pwd`, `git branch --show-current`, `git rev-parse HEAD`,
`git status --short`, `df -h . /tmp`, `uname -a`, `lscpu`, source/header review,
`runtime.verify_build`, `scx.verify_bundle`, `runtime.detect(None)`.
The default command sandbox failed before execution (bwrap RTM_NEWADDR); approved
sandbox escalation was used, without sudo. Existing Intel campaign was hashed
in full and not edited. 36 visits confirm intel-fixed6, 5/6, CPU 0,2,4,6,8,9,
CPU9 external load; current host has 4P+8E, online/allowed 0-15.
OpenMP state-only build 246eb832… passes sealed source/compiler/artifact checks;
intel-m4-no-temp does not match current sources and is NOT_VERIFIED for reuse.
Evidence: `new-a-workspace/state/integration-v2/intel-4-8-audit-20261125/`.
Known issues: fixed6 and pressure require 5/6 and six CPUs; exact historical AMD
A identity depends on absent external preserved files. ~2 GiB free at audit.
No kernel load or inference in Phase 0. sched_ext disabled.
Next milestone: explicit resource propagation, frozen preflight contract and
non-privileged configuration/build checks. Kernel loading stays manual.

# Status

## Intel and AMD release entry point

The public `placement` entry point completed 36 new Ryzen 5 5500U visits on AC, including 24 successful selected-child kernel visits. Eight-request throughput changes against Linux were −0.58% in ambient and −0.63% under cpu25. The separate native m4 `head64` smoke increased throughput by 6.99% in one pair with identical output tokens. [Portable AMD results](../new-a-workspace/experiments/amd-prefill-placement-ac-v1/portable-amd-recheck.md)

The published launcher prepared both kernel policies from a new shallow clone and from an existing single-branch `main` checkout. Updating kept the original `.git` directory, local `main` branch and untracked team file. A second invocation found the checkout up to date and reused the verified build. The historical AMD comparison's option parser resolves `integrated-runtime-research` and `amd-5-6`, and both saved B0 campaigns reproduce from their raw responses.

`scripts/run-cpu-experiment.sh` clones the shallow `integration-v2` branch or fast-forwards an existing checkout and runs the requested experiment. The CPU smoke, native m4 comparison, FULL kernel smoke and Lite placement comparison discover the local CPU envelope. The public modes use Korean diagnostics and have no temperature sensor, free-disk, free-RAM or AC admission threshold. An available external power reading is recorded in portable placement results. The fixed original AMD protocol still requires AC when invoked explicitly for historical reproduction.

The original 5500U placement study and historical baseline campaigns are published with their compact aggregate results. The release removes 8,986 historical entries (161,989,120 uncompressed bytes) from the checkout. The release also excludes 44 workspace-migration files (5,371,688 bytes). The files are preserved at `25ab433140eafc6cbb3b259b017c2a9252b37900`. [Launch instructions](../README.md#intelamd-cpu-실험) · [Archive and current inputs](../new-a-workspace/experiments/README.md)

Ryzen 5 5500U completed all three Linux smoke fixtures with the shared state-only OpenMP build. File syscall tracing during the test, verified build reuse, doctor, inference and ZIP collection observed zero thermal sysfs opens and zero workspace statfs calls. The host BPF build prepared both FULL checkpoints without a kernel load. The 4P+8E Intel fixture, 8-core AMD fixture, no-SMT AMD and CPU-quota tests passed. Physical Intel and a second AMD desktop are pending.

## Optional Prefill P-core selection

The integration-v2 scheduler includes `prefill-pcore` and a matched `neutral` control. Both use state-v2, selected-child registration and the existing guarded weighted-vtime dispatch. Only a registered task waking during active Prefill can claim an allowed, online, idle P-core representative. FULL records actual running starts per CPU and phase. Both variants export selection attempts and hits. [Intel/AMD smoke procedure](../new-a-workspace/experiments/team-integration-v2/INTEL_HANDOFF.md#prefill-p-core-옵션을-확인하는-짧은-실험)

On AMD Ryzen 5 5500U, kernel `7.0.0-43-generic`, the six policies built in both FULL and Lite. The host tests exercised the production selector with controlled idle masks. Both new checkpoints produced zero P representatives on this six-core AMD. A real-model Linux smoke completed eight concurrent requests and one single request, four output tokens per request, with identical warmup/measurement tokens, zero cross-request cache, per-request timings, and 14 state-v2 transitions including idle. The server exited with code zero and no live process-group members. The ordinary Linux smoke is recorded in `new-a-workspace/state/integration-v2/prefill-pcore-linux-smoke-01`. Intel hardware measurement is pending.

`bash scripts/integration_v2.sh test` passed 48 topology, 22 serving and 16 integration tests. The scheduler build ran the C receiver test and both production-selector host tests. `bpftool gen skeleton` opened all four new objects, and their 11 external function names were present in the running kernel BTF. The `neutral` objects have no idle-claim kfunc reference. The Intel 4P+8E fixture passed the normal resource resolver and checkpoint encoder with four preferred P representatives inside a six-CPU envelope. The AMD target encoded a zero-length preference inside its six-CPU envelope.

The shipped `bash scripts/prefill-pcore-smoke.sh linux` run is in `state/integration-v2/prefill-smoke-linux.PJG86j8c/linux`. Both cohorts' throughput and request timings were checked against the raw responses. A userspace replay fed its 14 published transitions through the C receiver and production selector, with one synthetic wakeup per transition. The simulated Intel candidate chose an idle P representative on the four Prefill transitions. The AMD configuration and both neutral controls used default selection throughout. See `state/integration-v2/prefill-pcore-host-replay.json`. Both final offline checkpoints are in `state/integration-v2/prefill-smoke-prepare.juPdlTDx`. The online controller in `prefill-smoke-scx.T3wPvix4` expired waiting for its first manual loader. The host remained in `sched_ext=disabled`. A new `bash scripts/prefill-pcore-smoke.sh scx` visit generates fresh operator commands.

With AC and direct loader access, both FULL objects passed the AMD selected-child smoke. Each receiver accepted 14 state transitions including four idle events. Both guards passed and both loaders detached cleanly. The two arms produced identical tokens, and `prefill-pcore` recorded zero P-core attempts and hits. The raw visit and deployment evidence are in `state/integration-v2/prefill-smoke-scx.I2XsWiIz`.

The Lite campaign completed 36 visits, with six paired blocks per load condition. For eight concurrent requests, `prefill-pcore` changed throughput relative to the same runtime on default Linux by −1.12% under ambient load (95% paired interval −3.56% to +0.23%) and +0.20% under `cpu25` (−0.99% to +1.34%). Under `cpu25`, mean server CPU time fell from 81.94 to 76.42 CPU seconds. All measured arms produced identical output tokens within each block. [AMD measurement report](../new-a-workspace/experiments/amd-prefill-placement-ac-v1/result-summary.md) · [Protocol](../new-a-workspace/experiments/amd-prefill-placement-ac-v1/protocol.json)

## Mixed workload overlap validation

Integrated the donor [cc68058](https://github.com/hsju2021/llama.cpp-fork/commit/cc6805881aac81d48f605ca285cce9778c0aea3f)
`/slots` parser hardening, fixture shape, regression test and API examples.
The overlap check accepts an object or a one-element array for `next_token`
and skips malformed snapshots. `bash scripts/integration_v2.sh test` passed
all 77 model-free tests, including 22 serving benchmark tests. Real-model
performance measurement is pending.

## Standalone integration workspace

The integration checkout now has an independent Git directory. Its branch,
upstream and working changes were compared before removing the old worktrees
and experiment folders. The workspace keeps the checkout, the original
`llama.cpp` directory and `model.gguf`. The model SHA-256 still matches.

After removal, a fresh OpenMP build, `doctor`, a real-model cohort smoke,
76 model-free tests and recalculation of the saved AMD confirmation passed.
The retained AMD results are self-contained for recalculation. Repeating the
historical B0/A experiment requires the original benchmark runtimes.

## Intel smoke host checks

Intel `smoke` and `m4` use relaxed host checks. Only a fresh build checks its
128 MiB free-space floor. Doctor and inference have no fixed disk gate.
Temperature sensors are skipped throughout the standard smoke path. Seventy-six
model-free tests passed. On AMD, the same OpenMP fixed6 launch and all three
smoke fixtures passed, and syscall traces of the test, doctor, inference and
collection stages showed no thermal sysfs reads or workspace disk checks.
A synthetic Intel 4P+8E topology selected four P-cores and two E-cores.
See the [Intel handoff](../new-a-workspace/experiments/team-integration-v2/INTEL_HANDOFF.md)
for the Intel hardware run procedure.

## 2026-11-25: published integration-v2 AMD performance

The published `fcb2e08` OpenMP research profile completed two B0/A/integration
confirmation campaigns on Ryzen 5 5500U, using the default Linux scheduler.
All 32 primary pairs were technically valid with equal warmup and measured
output tokens. Relative to the historical source rebuild, the integrated build
improved cohort throughput by 17.92–18.11% in ambient and 32.88–37.43% in cpu25.
The [AMD result and raw audit](../new-a-workspace/experiments/amd-published-direct-v1/result-summary.md)
record the frozen workload, exact gains, and scope.

## 2026-11-24: integration-v2 development

The separate integration-v2 worktree builds the R numerical path, semantic
resource decisions, selectable persistent CPU pools, and optional state-v2
publication from its own source tree. The canonical run command verifies build
inputs and mapped project libraries. The first AMD OpenMP and native composition
checks passed. An awake/resumed token difference in a multi-cohort visit was
reproduced in unchanged rebuilt B0 and A. Matched-history comparisons across the
three runtimes are exact, and separate fresh-server heldout visits match the
preserved output prefixes.

The topology donor contributes CPUID and hybrid configuration. Current-kernel
FULL/Lite objects, loader, selected-child and receiver tests compiled. A manual
kernel checkpoint is needed for native verifier and state delivery evidence.
Intel native execution is pending. Current evidence, failures, and remaining
steps are recorded in the
[integration report](../new-a-workspace/experiments/team-integration-v2/professor-integration-report.ko.md).

## 2026-11-23: preserved NEW_A workspace and Intel handoff

Added `new-a-workspace/` alongside the existing base project, preserving its
history and code. Models, frozen runtime binaries, caches, and duplicate archives
are excluded. The portable script builds historical B0 and the retained A/R source
recipe with identical AVX2/OpenMP options and compares B0_L, F6_L, and A_L under
the default Linux scheduler. It never loads BPF or changes system configuration.

Validation completed on AMD Ryzen 5 5500U, targeting Intel i5-1240P / Ubuntu:

- Both fresh server builds passed; source/overlay/compiler and loaded DSO identities recorded.
- 15 smoke visits completed (156 requests including warmup, 16 output tokens/request).
  A/F6 and A/B0 token equality passed for both concurrent cohorts, two singleton
  cases, and a concurrent cpu25 case. Cache reuse, affinity, actual CPU load,
  policy decisions and OpenMP team sizes were checked.
- Under cpu25, A selected five workers in all 15 measured eligible Decode calls;
  F6 selected six. All owned processes exited normally; sched_ext stayed disabled.
- `python3 -B new-a-workspace/tools/test_intel_experiment.py`: 9 tests passed.
- `make -j2 check`: passed; 51 Python tests with one expected skip because the
  separate `.deps` semantic fork is absent, plus shell checks. No kernel load.
- Packaged historical performance recalculation: 20 contrasts and two pool
  conditions passed; no new inference was used for that recalculation.

Exact local smoke command, from `new-a-workspace/`:

```bash
bash scripts/intel_experiment.sh smoke --allow-non-intel \
  --baseline-repo /home/codinghuman/projects/llama.cpp \
  --model /home/codinghuman/projects/new-a-workspace/models/model.gguf
```

Known limits: Intel hardware, Intel performance and Intel sched_ext loading are
NOT_RUN. Full pilot/confirmation is NOT_RUN. This short smoke makes no gain claim.
The first UI alias-header build failure is retained with its recipe-2 fix.
Original model, source and best A frozen runtimes passed preservation hashes.

Next milestone: teammate runs the [Intel guide](../new-a-workspace/docs/INTEL_EXPERIMENT.ko.md).
See [compatibility results](../new-a-workspace/docs/INTEL_COMPATIBILITY_CHECK.ko.md)
and [Codex handoff](../new-a-workspace/docs/INTEL_CODEX_HANDOFF.ko.md).
Raw local check artifacts are in `new-a-workspace/experiments/intel-portability-check-v1/`.

## Milestone 6: baseline sched_ext validation suite

Status: implemented, built, and non-privileged-tested; ready for the next
manual validation run. The suite did not load, attach, stop, restart, or unload
the scheduler. Final read-only sched_ext state remains `disabled`.

### Verified Milestone 5 baseline

`results/manual/milestone5-summary.txt` records a passing selected-child test
on Ubuntu kernel `7.0.0-28-generic`: the active scheduler was `llama_simple`,
`SCX_OPS_SWITCH_PARTIAL` was enabled, the shell and launcher parent remained
policy `0` with `ext.enabled = 0`, and the selected finite `cpu_burn` child was
policy `7` with `ext.enabled = 1`. Its launcher propagated success as exit `0`.
With sched_ext disabled, the launcher refused execution with exit `1`.

### Milestone 6 implementation

Added or changed files:

- `tests/sleep_wake.c` and `build/bin/sleep_wake`: finite sleeping/waking
  workload with periodic machine-readable progress lines.
- `tests/cpu_burn.c`: unchanged scheduling behavior, now emits bounded
  machine-readable progress lines and a final result record.
- `scripts/run_validation.sh` and `scripts/validation_runner.py`: manual suite,
  dynamic affinity discovery, process-group cleanup, progress monitoring,
  JSON Lines records, and text summary generation.
- `tests/test_validation.py`: non-privileged parser, CPU-mask, JSON Lines,
  aggregation, command-failure, timeout, cleanup, and disabled-state tests.
- `Makefile`: builds `build/bin/sleep_wake` and includes the new non-privileged
  tests in `make check`.
- `docs/VALIDATION.md`: exact manual operator procedure and pass/fail criteria.
- `docs/STATUS.md`, `docs/PLAN.md`, and `docs/GENERATED.md`: current milestone,
  non-privileged-check, and generated-artifact records.


### Milestone 6 preflight repair

Root cause: the original preflight used `/sys/kernel/sched_ext/name` and read it
only when that top-level file existed. On the recorded Ubuntu kernel
`7.0.0-28-generic`, the enabled layout reports state at
`/sys/kernel/sched_ext/state` and the active ops name at
`/sys/kernel/sched_ext/root/ops`; there is no top-level `name` file. The old
existence check therefore assigned `None` and rejected `llama_simple`.

`scripts/validation_runner.py` now reads `/sys/kernel/sched_ext/root/ops`
first. The older `/sys/kernel/sched_ext/name` is retained only as a documented
fallback for kernels that expose it. A custom `--ops-path` is test-only and,
like `--state-path`, is rejected unless `--dry-run` is set.
`tests/test_validation.py` covers accepted `llama_simple`, rejected alternate
names, a missing ops-path diagnostic, and that safety rule. No BPF, scheduler
policy, or `SCX_OPS_SWITCH_PARTIAL` code changed.

The BPF program and loader are unchanged. `SCX_OPS_SWITCH_PARTIAL` remains in
`src/llama_scx_simple.bpf.c`; no CPU-selection behavior, DSQ selection/order,
slices, queues, instrumentation, phase-aware policy, or llama.cpp support was
added. Normal `SCHED_NORMAL`, `SCHED_BATCH`, and `SCHED_IDLE` tasks remain under
Linux fair scheduling.

### Validation scenarios and criteria

- `single_cpu_bound`: one finite selected `cpu_burn`; requires child progress
  and a propagated zero exit.
- `under_subscribed`: `max(1, allowed_cpu_count - 1)` finite CPU children. A
  one-CPU caller runs one child and is explicitly marked degraded.
- `over_subscribed`: `allowed_cpu_count + 1` finite CPU children; all must
  progress and complete before their explicit timeouts.
- `affinity`: valid inherited-mask single-CPU and, where possible, multi-CPU
  selected children; `/proc` observed masks must exactly match requested masks.
- `mixed_sleep_wake`: finite CPU and finite sleeping/waking children together;
  both types must produce progress and exit zero.
- `expected_exec_failure`: a nonexistent executable must yield launcher exit
  `127`; this detected failure is a pass.
- `expected_timeout`: a long finite workload exceeds a one-second explicit
  timeout; the test passes only if timeout is detected and the launcher process
  group is cleaned up.
- `inactive_scheduler`: a separate post-unload check passes only when the
  launcher refuses before forking with exit `1` and a clear inactive-state
  message. It never stops a live scheduler to obtain this condition.

Every scenario writes one schema-versioned JSON object per line to
`results/validation/YYYYMMDD-HHMMSS/results.jsonl` and a readable summary to
`summary.txt`. Records include scheduler state/name, complete inherited CPU
mask, PID/affinity/exit/progress/timeout fields, log paths, and failure reason.
A live process without new workload progress for 2.0 seconds fails its scenario
and has its own process group terminated.

### Non-privileged build and test result

Commands run without sudo:

```text
make clean
make -j"$(nproc)"
make check
```

Result: successful build of the loader, selected-child launcher, CPU workload,
and sleep/wake workload. Checks passed the sched_ext ABI guard, matching-kernel
UAPI compilation guard, finite workload runs, existing launcher dry-run test,
and fourteen validation tests, including root/ops preflight regression coverage. The dry-run tests use only a temporary fake enabled
state and `llama_scx_child --dry-run`; no child policy is changed.

### Known limitations and next checkpoint

The full scheduler-dependent suite has not been run by the agent. It requires
the user to manually start the foreground loader and preserve loader/verifier
output and scheduler exit dumps. The over-subscription scenario intentionally
refuses if the operator-selected safety ceiling is below the required
`allowed_cpu_count + 1`, rather than reducing the requested coverage silently.

After explicit approval and following `docs/VALIDATION.md`, the exact next
manual command is:

```sh
./scripts/run_validation.sh
```

## Milestone 7: bounded sched_ext instrumentation

Status: implemented, built, and non-privileged-tested; ready for manual
instrumented verification. No scheduler was loaded, attached, stopped, or
restarted for this milestone. Milestone 6 manually passed 7/7 scenarios; its
recorded evidence is `results/validation/20260806-132646/` and
`results/manual/milestone6-summary.txt`.

### Files and behavior

- `include/llama_instrumentation.h` defines schema version 1 and shared bounded
  map layouts.
- `src/llama_scx_simple.bpf.c` adds observation-only counters, live tracking,
  completed task records, and `disable` cleanup. Its existing select-CPU, DSQ,
  vtime, slice, and partial-switching decisions are unchanged.
- `src/llama_scx_simple.c` adds `-o/--output-dir`, collision-safe directory
  creation, `instrumentation.json`, `summary.txt`, and concise exit output.
- `scripts/instrumentation_report.py` and `tests/test_instrumentation.py` add
  non-privileged schema, aggregation, collision, summary, and source-path
  regression coverage.
- `docs/INSTRUMENTATION.md` contains the manual procedure and definitions.

### Maps, cleanup, and metric definitions

`instrumentation_cpu_stats` is a one-key `BPF_MAP_TYPE_PERCPU_ARRAY` whose
values contain enqueue, direct-local insertion, shared-DSQ insertion, dispatch,
running, stopping, runtime, queue-wait, migration, and failure counters.
`live_task_stats` is a fixed `BPF_MAP_TYPE_HASH` of 1,024 PID-plus-start-time
keys. `completed_task_stats` is a separate fixed 1,024-entry hash for bounded
final records. `tracking_state` is a one-entry array holding current and peak
tracked counts, updated only on enable/disable.

Enqueue means `llama_simple_enqueue` invocation. Direct-local means the existing
idle-selector local insert; shared means the existing enqueue shared-DSQ insert.
Dispatch means the actual baseline `dispatch` callback. Runtime is `running` to
next `stopping`, charged to the stopping CPU. Queue wait is the latest
enqueue-callback timestamp to next running and is overwritten by a newer
enqueue; direct local-DSQ activations from `select_cpu` may not contribute.
Migration means a CPU change
between successive running callbacks. Full definitions and limitations are in
`docs/INSTRUMENTATION.md`.

`disable` snapshots a live record to the completed bounded map and deletes the
live map entry. The key's start time prevents PID-reuse merging. A missed cleanup
can leave a bounded stale entry until unload; capacity, update, lookup, tracking-state lookup, cleanup,
and completed-record failures are counted. Task storage was evaluated but not
chosen because its population is not capacity-bounded. Instrumentation failures
never gate existing scheduling calls. Expected overhead is per-CPU counter work,
a bounded hash lookup, and a short task-local spin lock in existing callbacks.

### Non-privileged result and next checkpoint

Commands run without sudo:

```text
make clean
make -j"$(nproc)"
make check
```

The final check includes the existing baseline guards and validation tests plus
nine instrumentation schema/source tests. The next manual instrumentation
command, after explicit approval and the documented disabled-state check, is:

```sh
sudo ./build/bin/llama_scx_simple -v -o "results/instrumentation/$(date -u +%Y%m%d-%H%M%S)"
```

Use the exact operator procedure in `docs/INSTRUMENTATION.md`; do not use this
command automatically or under the agent.


## Milestone 10B: neutral /proc/stat utilization validation

Status: standalone tooling and brief smoke checks PASS; full manual
10 s baseline / 20 s stress / 10 s recovery validation NOT TESTED. M0-M9
remain accepted as per the current project state; older milestone entries above
are historical. No scheduler, phase integration, BPF map, or llama.cpp change.

Added `scripts/sample_cpu_util.py`, `scripts/run_m10b.py`,
`tests/test_m10b.py`, and `docs/M10B.md`. The sampler uses interval deltas,
excludes double-counted guest fields, records actual monotonic intervals, and
emits invalid rows for counter regressions. The helper logs load transitions,
cleans up only its own child group, and summarizes complete intervals.

Non-privileged checks: Python compilation, seven focused tests, `make -j2`,
selected-CPU CSV/error checks, actual worker affinity/SCHED_OTHER inspection,
and Ctrl+C process-group cleanup all passed. A preserved 1/2/1 s smoke run in
`results/m10b/20260911-smoke/` showed CPU 2: 2.81 -> 100.00 -> 0.91 percent;
CPU 4: 0.00 -> 100.00 -> 0.00 percent. All 504 CPU rows were valid. This is
short smoke evidence, not a full M10B reliability claim. Full commands,
limitations, field definitions, and initial dirty status are in `docs/M10B.md`.

Next manual command (unprivileged, from repository root):

```sh
m10b_run="results/m10b/$(date -u +%Y%m%d-%H%M%S)-step"
python3 scripts/run_m10b.py run --stress-cpus 2,4 --output-dir "$m10b_run"
cat "$m10b_run/summary.csv"
```

Next checkpoint is M10B result analysis. M11 and all scheduling policy work
remain deferred. No commit, reset, stash, clean, or privileged runtime
operation was performed. Pre-existing dirty files were preserved.

## Milestone 11: semantic llama-server phase marker integration

Status: PASS. Scheduler/semantic builds, ABI validation, unprivileged tests,
privileged struct_ops load, PID-specific uprobe attachment, selected-child
isolation, and end-to-end marker/callback evidence passed on the validated
`7.0.0-29-generic` laptop. The accepted controlled request produced 8 begin and
8 end events, 1 PREFILL and 7 DECODE begins, zero semantic failure counters,
inactive/UNKNOWN final state, and nonzero PREFILL/DECODE running observations.

The fixed clean semantic provider is
`../llama.cpp-semantic@5219055a578fd741e029e81fefef6f3a5695086d`.
Its server stores PREFILL or DECODE on each token when adding it to the shared
batch, reduces each submitted/retried range to UNKNOWN=0, PREFILL=1, DECODE=2,
or MIXED=3, and emits an 80-byte v1 C marker around synchronized decode work.
The built marker-bearing shared objects expose default-visible decode and
worker symbols. The fork was not modified.

M11 adds scheduler-owned, pid-specific decode begin/end uprobes in the existing
BPF object. Begin copies and validates the v1 event with
`bpf_probe_read_user()`, explicitly translates all four phases, and publishes
bounded TGID scalar state. End clears only a matching run/call/retry/phase.
The selected-child launcher uses a one-shot authenticated registration
handshake so the loader can attach to the exact exec'd SCHED_EXT child. The
handshake carries no phase events. The old SOCK_SEQPACKET phase source remains
available, and the loader rejects simultaneous socket and uprobe sources.
The corrected manual checkpoint runs only the loader as root. It passes the
invoking normal user's UID through `--phase-uid`; the launcher and semantic
server run as that user. Runtime PASS also requires UID evidence plus
SCHED_NORMAL shell/launcher, SCHED_EXT server, matching registration/target
TGID, and no unrelated SCHED_EXT task.

Phase remains observation only. Select-CPU, local/shared DSQ choice, dispatch,
slice, weight, vtime, affinity, migration policy, and
`SCX_OPS_SWITCH_PARTIAL` are unchanged. M10B and `/proc/stat` are untouched.
Marker synchronization changes timing, so no performance-neutrality claim is
made.

The exact audit, ABI offsets, ELF symbols, counters, constraints, and
three-terminal debug commands are in `docs/LLAMA_PHASE.md`.

## Milestone 11R: reproducible semantic baseline release

Status: release tooling implemented; unprivileged verification is recorded in
the release-candidate audit. A fresh-machine privileged reproduction remains a
manual post-push acceptance test.

M11R adds a canonical external revision manifest, ignored repository-local
semantic dependency, Ubuntu capability/bootstrap checks, deterministic
CPU-only semantic and scheduler builds, generated reproducibility metadata, and
a one-terminal runtime validator. Only `llama_scx_simple` is invoked through
sudo. The launcher and semantic server remain the invoking normal user, and
the validator proves selected-TGID isolation before sending the controlled
request.

Every M11R run uses a unique `results/m11r/` directory for loader/server/
validation logs, request/response, environment and isolation records, and the
final instrumentation report. Targeted cleanup runs on success, failure,
SIGINT, and SIGTERM and verifies sched_ext returns to disabled. No scheduling
policy dimension is changed in M11R.

## Integration v2 CPU runtime and selected-child strategies

AMD OpenMP and native clean builds used the same canonical source and verified
exact model fixtures, lifecycle, pool recovery and manual BPF preparation.
Adaptive and fixed thread roles, persistent pool, native Batch priority/park,
SSE, mixed cap128 and scoped head64 are summarized in the integration report.

The current kernel admits preparation of FULL and Lite configurations with
observe, Decode handoff and two previous-CPU strategies. These are compiled,
with kernel verifier, attachment, real dispatch and detach pending operator
execution. Intel uses the same source recipe and still needs native validation.

See [the Intel handoff and kernel procedure](../new-a-workspace/experiments/team-integration-v2/INTEL_HANDOFF.md).

The Intel Linux wrapper skips CPU temperature checks in build, doctor and
inference. Disk requirements are greater than 128 MiB for the build and 32 MiB
for validation and inference.

## H call-scoped Prefill integration: nonprivileged validation complete (2026-12-02)

Work is isolated on `feature/new-a-prefill-gate`, based on a7ec61c. The original
dirty worktree and its experiment results remain untouched. Verified all 108
sealed preparation source hashes in the final standalone HDQL campaign.
The imported H BPF source is 137df2edd674a60fe7fcc74bd5e40744abb69e7f2742dfee96896c36a7292696.
D/X are native test references; Q/L and the arithmetic A candidate are excluded.
H state/generation/call-boundary semantics are retained. Loader integration uses
the existing dynamic owner/CPU Guard, replacing the experiment PC constants.
Root assets are isolated in a new product installation with no sudoers changes.

The existing `integration_v2.sh` routes explicit h-test/h-build/h-check/
h-install/h-prepare/h-preflight/h-run commands; run.sh accepts --h-prefill-gate.
Existing defaults stay intact. Ordinary CPU/AMD tests do not gain H's libbpf
development dependency. Current state-only engine is rejected; a separate
unchanged-source OpenMP/all-markers engine build passed.

The original integration tests passed 101 cases; H passed 68 native/process/IPC
cases plus 48,000 actual-selector scenarios. Root CI tests passed 7+10 cases.
Shell/Python syntax passed. H static checks passed 12 programs, PARTIAL flags8,
400-byte mmap state and byte/relocation identity of eight D callbacks. All 12
legacy FULL/Lite policy variants and their C checks built without loading.
Doctor resolved this host to 4/8, HTTP8, detected P4+E4 CPUs; actual H parallel1
worker/runtime validation remains pending. Archived H validators accepted all
eight saved H visits, without turning them into new port runtime evidence.

Actual mock process tests reproduced STOP/proc/pidfd exit code71. Keep control
through target reap, and wait only a clean STOP's same pidfd for the existing
bounded poll interval. A live identity mismatch is still rejected. Native H
state and BPF policy semantics remain unchanged. First and cleanup errors,
SIGINT/SIGTERM cancellation and privileged-peer authentication are tested.

Historical HDQL observed H-D completion mean -7.091871 ms (6/2 wins/losses),
95% interval [-134.366096,+120.182354] ms. Prefill mean -31.290250 ms. Global
superiority remains inconclusive; STRICT_ACCEPTANCE=FAILED, safety_verdict=FAIL,
OVERHEAD_REVIEW_REQUIRED are preserved. Linux was absent from that comparison.

Original dirty files, branch/HEAD and kernel43/44 main/Pilot raw hashes remain
unchanged. No sudo, installation, load/attach, inference or performance
experiment was run. The operator instructions and exact manual commands are
in `new-a-workspace/docs/NEW_A_PREFILL_GATE.ko.md`; portable validation and
limitations are in NEW_A_PREFILL_GATE_VALIDATION.ko.md and its JSON counterpart.
All actual privileged/LLM acceptance items are NOT_RUN; historical safety FAIL
is unchanged. Next milestone: review the draft PR, then obtain separate manual
kernel/functional approval. Do not infer safety or performance acceptance from
the nonprivileged checks.

## CI patch-history correction (2026-12-02)

The initial push and draft PR checks passed syntax/unit steps but failed
whitespace. Checkout depth1 hid the parent; `git show --check HEAD` treated the
whole historical tree as additions, reporting pre-existing Frozen/vendor
whitespace. Those source/results files remain untouched. Fetch full history and
check the actual PR base or push-before diff with the same strict `--check`.
Do not silently treat a shallow boundary as a real root commit. Five fixture
tests reproduce the shallow false positive, reject missing history and new bad
whitespace, and check real-root/new-branch cases. The 17 existing root CI tests
remain; no scheduler/runtime/guard acceptance rule changes. The H build/source
identity still verifies after this CI-only change. Draft PR #1 remains pending
manual kernel/functional review.


## H registered-startup503 repair and official single-terminal owner (2026-12-02)

Audited the real 43fa7e4 attempt without changing its files. Product primary was
HTTP503 during model loading; cleanup killed the selected target before any ARM.
The actual C out branch then recorded H_STOP16/H_STOP_EVENT7. ABI1 and registered
identity were initialized; process/task cookies bind at the first armed marker.
The old local supervisor interrupted in-progress product cleanup after Loader1.

Keep BPF/Loader/state/channel/identity and all scheduling algorithms unchanged.
Accept only the reviewed GET /health Loading model503 as a startup state, within
the original deadline; record health observations. All other HTTP errors remain
fatal and POSTs are never retried. Official h-once owns the full lifecycle and
drains product cleanup after a Loader exit instead of injecting premature SIGINT.
Explicit controller-only receipt migration preserves the old root manifest and
native bytes; no native rebuild/copy, sudoers, power, or service changes.

The production C lifecycle and selected-child fork/exec/registration/wait are
included directly in a new connection test; kernel authority/maps/probes and LLM
are explicit doubles. Original43fa reproduces503 -> STOP16/event7/ARM0; corrected
connection reaches 503 ->200 ->3 ARM/DISARM ->STOP with no H error. Userspace FD
counts return4->4. ABI/protocol/cookie faults, early exit, deadlines, SIGINT/TERM,
ACK/EOF/PID races and first/secondary failure evidence are checked. Details and
limitations: NEW_A_PREFILL_GATE_STARTUP_REPAIR.ko.md. Real new root install,
verifier/attach/inference remain NOT_RUN. Keep Draft PR pending actual validation.

Commands: integration_v2.sh test; h-test --output new-report.json; Python/root CI
checks; staged-receipt static check of unchanged native assets. Next milestone:
commit/push validated product changes, prepare one manual operator command on a
new path, then audit its actual result separately. Preserve all old failures.


Final local checks:115 H/connection/owner tests and48000 selector scenarios PASS;
existing101 integration cases and22 root CI cases PASS. Reused native static
check PASS_NOT_VERIFIER. Manifest migration itself is tested only with a
privilege boundary double; real root update remains NOT_RUN. Check-only pending
migration is REQUIRED_NO_LOAD/exit2, never functional failure/PASS. Source hashes
and before/after state are recorded in STARTUP_REPAIR_VALIDATION.json. Actual
operator command is prepared separately with the final branch HEAD and a new
attempt path; do not reuse either prior failure. No kernel or inference run.


Pre-publish real read-only preparation caught a missing relaxed_host_checks
Namespace default in the new owner resource factory. Match official h-prepare's
strict False/action defaults, add a real resolver/topology regression, and keep
the failed check evidence. Final complete H suite116 plus48000 selector cases
PASS; no real privilege/kernel/inference action. Recheck the final clean commit
before publishing the single operator command.

## 2026-12-02 — H 실제 단일 터미널 성공 증거 감사

- 사용자 실행 커밋 `5e1c4e8ffc93b294d12bdd95a6d2e3e2b29ccf8b`, kernel 7.0.0-44의 `H_ONE_TERMINAL_FUNCTIONAL_PASS` 저장 증거 49개 파일을 읽기 전용으로 감사했다. 이 문서 갱신에서 sudo/install/load/추론은 0회이며 정책·제품 코드는 바꾸지 않았다.
- 초기/root backup receipt → 실제 controller-only 갱신 receipt → checkpoint source seal을 Git 실행 커밋과 대조했다. 기존 서버/H BPF/Loader/child·DSO의 11개 native 자산과 Frozen GGUF 해시는 그대로다.
- 실제 loading503 34회 후 ready200을 확인하고 세대1–3의 warmup2/measured1을 완료했다. ARM/DISARM/STOP=3/3/1, Prefill6/6, Decode381/381, 오류0, gate/armed/call_depth0, stopped1. 920/128·cache_n0·deterministic text·worker SCHED_EXT/동일 P4+E4 mask를 확인했다.
- 측정 HTTP17555.058659ms, 제어 포함17556.759805ms, Prefill11461.657ms/80.2676tok/s, Decode6087.468ms/21.0268tok/s. n=1이며 warmup과 합산하거나 성능 우위로 해석하지 않는다. 요청별 Process CPU/Migration과 token IDs는 NOT_AVAILABLE다.
- 저장된 Cleanup PASS, 모든 직접 관리 stage 종료0, call links2/2/error0, 소유 프로세스/socket 부재, 최종/감사 시 disabled를 확인했다. 비특권 `bpftool link show`는 Operation not permitted이므로 global link/FD inventory는 NOT_VERIFIED다. 실제 sudo 만료 재인증·오류/신호 정리는 NOT_RUN이다.
- 재계산: 원 checkout의 `python3 new-a-workspace/state/integration-v2/h-functional-success-audit-20261202/audit.py`. 공식 read-only verify_bundle/server_contract/validate_terminal/verify_loader와 ACK/fixture/raw/hash 비교를 수행했다. 이전 실패 seal과 원 사용자13개 파일 해시는 동일하다. 대용량 raw와 개인 설치 자료는 공유하지 않는다.
- 문서 게시 검사: 필수 root CI Python tests 7+10+5=22 PASS, shell/Python syntax·문서의 bash/embedded Python 구문·Markdown 링크·JSON 수치/개인 경로 배제·diff 공백 PASS. 코드 변경이 없어 기존 빌드를 해시와 공식 read-only 계약으로 재검증했으며 재컴파일하지 않았다.
- 공개 증거·한계: `new-a-workspace/docs/NEW_A_PREFILL_GATE_FUNCTIONAL_VALIDATION.{ko.md,json}`. 기본 사용 문서에 실제 검증 결과 및 팀원 configuration/단일 터미널 명령을 추가했다. 이전 비특권/실패 단계 문서와 과거 STRICT_ACCEPTANCE=FAILED/safety_verdict=FAIL/OVERHEAD_REVIEW_REQUIRED는 보존했다.
- 다음 단계: Draft PR에서 범위 검토. 다른 커널/호스트, 실제 오류 정리·만료 인증 및 대조 성능 검증은 별도 승인 후 진행한다. 이번 요청에 새 실험은 포함하지 않는다.

## 2026-12-02 — 통합 Linux/D/H 새 대응 캠페인 준비

- 출발점은 clean feature/new-a-prefill-gate 014f426, 기존 H 실제 정상 기능 커밋5e1c4e8이다. 원 사용자 root worktree·미커밋13파일·H 정상/실패 증거와 연구 raw를 보존한다. 이 작업의 실제 sudo/install/load/추론/성능 횟수는0이다.
- 공식 integration_v2.sh에 cdh-*를 추가했다. 기존 성공 Product/Supervisor를 상속하고 원본 H 정책/Loader/client/health 분류/cleanup을 재사용한다. 공통 통합 server/client/시계·출력·캐시·warmup2/measured1·기존 냉각을 연결했다. exact D source ef1a0d4를 최종 계약8408ad5 입력·독립 파일과 대조해 제품 경로에 포함했다. Q/L/observe 대체는 없다.
- 기존 research broker의 서버4f9a99d와 통합 서버b3273d5가 달라 재사용하지 않는다. 새 root namespace의 고정 native broker·D Loader·객체만 준비하고 H engine/DSO/model은 빌린다. root actual 설치는 NOT_RUN이다. one-off 설치는 sudo가 직접 인증하며 이후는 cache-independent sudo -k -n 고정 경로, 부모/실제 controller 문맥을 load 전에 점검한다. 넓은 NOPASSWD/sudoers timeout/keepalive는 없다.
- 정적/native 빌드: D10 programs/PARTIAL8/H map·call probes 없음, D/H 공통8 callbacks의 명령·relocation 동일, libbpf open-only, Loader/broker Werror, visudo syntax PASS. 실제 verifier/attach는 NOT_RUN이다. kernel/BTF/boot/UID/allowed/selected/자산 hash에 root 동작을 봉인했다. broker 자기참조 hash를 만들지 않고 broker/policy 뒤 receipt·manifest를 생성한다.
- 기능6세션과 성능6블록18방문을 봉인하며 정상8구간을 단일 terminal이 관리한다. 기존42attempts/12invocations/5400s segment/32400s cumulative/600+390s reserve를 유지한다. 3방문=2970s, 2블록5940s는 초과하므로 한 블록씩 진행한다. 완료 raw 재검증 후 skip, 실패 자동재실행 금지, pre-load 명시 승인·Cleanup·identity 조건 외에는 RESUME_BLOCKED다.
- 실제 공통 Python startup/HTTP·C D/H lifecycle/등록·H ACK/STOP을 일반 사용자 모의 프로세스로 검증했다. kernel/LLM/권한만 대역이다. 새 comparison signal override의 group 인자 누락을 Ctrl+C 시험으로 발견해 수정했고 소유 mock 잔존1개를 pidfd로 정리한 기록도 남겼다. 준비/실패/timeout/실제 SIGINT·FD/exit 경쟁, logical24방문/8구간/clean-boundary resume/skip·분석 schema/check-default를 검증했다. 기존 H116+48,000 selector, 통합101, root CI22 PASS다. 최종 CDH 검사는 ignored tests-release.json/log에 보존한다.
- 현재 실제 H root 자산·GGUF·P4+E4·4/8/HTTP8/parallel1·AC/전원/70°C를 공식 prepare/preflight로 비특권 점검해 SHARED_PRODUCT_PREFLIGHT_PASS_NO_LOAD였다(48°C). 전원은 AC/Turbo off/powersave/EPP performance/P1.7GHz/E1.2GHz로 유지했다. clean release commit에서 cdh-campaign --check를 다시 실행한다. 실제 worker·신규권한·D kernel 검증은 아직 남는다.
- 디스크는 모델/engine 추가복사0, 새 root 파일 약1.4MB다. 필수624MiB(빌드)/592MiB(실행), 권장1GiB를 구분하고512MiB reserve·64MiB raw budget을 유지한다. 기존 데이터 삭제/강제반복/시간 한도 확대를 하지 않는다.
- 분석은 새 measured18개만 사용한다. H−D 완료시간1차, H−C/D−C 및 phase/HTTP 보조. Student t df5, 평균/중앙값<0·최소5승·95% 상한<0·모든LOO<0을 사전등록한다. Process CPU/Migration/token IDs/P-E 체류시간은 NOT_AVAILABLE, Decode 비열등 한도 미설정, 기존 STRICT_ACCEPTANCE=FAILED/safety_verdict=FAIL/OVERHEAD_REVIEW_REQUIRED 유지다.
- 상세 사용·권한·경계·예산·제한은 new-a-workspace/docs/NEW_A_CDH_CAMPAIGN.ko.md. 현재 PC의 별도 준비 자료는 원 checkout state/integration-v2/cdh-preparation-20261202/에 보존한다. 다음 단계는 clean commit/공식 check/사용자 단일 터미널 명령 제공이며 자동 실행·자동 merge는 하지 않는다.

- Release 확인: eedbf51의 새 protocol/schedule 및 공식 cdh-campaign --check가 CDH_PREPARATION_PASS_NO_LOAD였다. 실제 RootH/모델/환경 검증이며 sudo·설치·attach·추론은0이다. 새 CDH19개 비특권 검사도 PASS, 원 H 성공49파일·실패로그·사용자13파일 hash는 동일하다. 문서-only 후속 commit 뒤 최종 protocol의 HEAD만 새 사전등록 경로에 고정해 check를 반복한다.


## 2026-12-02 — CDH D 초기화 실패 감사·수정

- 실제 실패 콘솔/ledger/raw를 읽었다. C Audit1회(warmup2/measured1)만 성공, D Audit은 객체10프로그램 identity 출력 직후 H 공용 count==12 검사에서 EUCLEAN으로 exit1, tee0, WAIT_READY였다. D 서버/요청·H·성능은 미시작. product_failure=null과 후속 Root broker/tee Cleanup 감사 오류를 모두 보존했다. 기존 C는 공식 revalidate PASS다.
- H 원본/스케줄링 알고리즘을 바꾸지 않고 원본 SHA를 고정한 D 전용10프로그램 identity helper를 생성한다. 전체10 callback bytecode/relocation이 이전 D와 동일하고 H 공통8개도 동일하다. 기존 모의 검사가 skip했던 실제 generated loader.c/new_a_object_load/runtime_identity_loaded를 테스트에 연결했다.
- 수정 전 같은 실제 D ELF에서10program 출력→EUCLEAN/exit1/준비 신호 없음 재현. 수정 후 실제 campaign→ComparisonSupervisor→공식 CLI→D C Loader/서버 등록/H native+client/HTTP를9방문(기능6+한 블록) 연결하고 완료 seal 재검증·skip 확인. 커널/root/LLM/긴 냉각 대기만 대역이며 실제 verifier·attach·LLM은 NOT_RUN이다. 별도 logical24/analysis, 기능 gate, EOF/timeout/SIGINT·첫+정리 오류·schema·실패 후 다음방문 차단도 검증했다. CDH25 PASS, 기존 H116+48000 selector PASS, 기존 integration24·root CI22 PASS.
- 일반 앱 실행은 PID/comm 관측·안내로 변경하고 인자 저장/자동 종료/우회 승인을 제거했다. 캠페인·대상 서버/Loader/제어 소켓·독점 lock·sched_ext·identity·권한·전원·온도·시간 예산은 유지한다. 실패 콘솔은 visit/policy/primary/product/cleanup/exit/증거 위치를 함께 출력한다.
- 기존 ledger/attempt/콘솔/설치 hash를 보존한다. loaded D 실패+Cleanup 미검증+source/Loader/receipt 변경으로 기존 캠페인 RESUME_BLOCKED/NEW_CAMPAIGN_REQUIRED다. --supersedes는 기존 tree/원시 재검증/환경·설계 동일성을 봉인하고 이전2시도/1구간/189.046916초를 원래 한도에서 차감하며 표본은 이식하지 않는다. 새 정상24세션/8구간 이후 전체26시도/9구간; 자동 재시도는 없다.
- 공식 native 빌드 Werror·libbpf open-only·D10/PARTIAL8·visudo syntax PASS_NOT_VERIFIER. 빌드 scratch는 tmpfs, 영구 설치 준비물 약1.4MB만 저장하고 model/server/H 자산 복사0. 실제 설치/sudo/load/추론0. 새 고정 root 자산 갱신은 사용자 단일 실행기 안에서 전경 인증으로만 수행한다. 기존 root 설치는 남긴다.
- 비공개 증거는 원 checkout state/integration-v2/cdh-visit-repair-20261202/의 이전 tree seal·성공 감사·before/fixed 연결·tests-release·native·D-policy-before-after에 있다. 공개 문서는 NEW_A_CDH_CAMPAIGN.ko.md의 실패 수정 절과 NEW_A_CDH_PREPARATION_VALIDATION.json repair를 따른다. 최종 clean commit에 새 계약과 공식 --check를 준비하며, 실제 기능6/성능18·권한·verifier·전역 link/FD는 별도 실제 검증으로 남긴다. 과거 safety FAIL/STRICT FAILED/OVERHEAD REVIEW 판정은 유지한다.

## 2026-12-03 — Prefill 손실의 저장 증거 감사와 최소 진단 설계

- 기준 H2a67a7f와 N b7b8cde 및 원 사용자 변경을 보존하고 문서/저장 감사 도구만 독립 research/new-a-prefill-loss-audit 브랜치에 작성했다. 새로운 정책 후보·진단 collector·서버/모델 복사·native 재빌드는 없다.
- 실제 공식 campaign.revalidate로 CDH 기능6+성능18 전체24세션/72 HTTP와 raw seal·이전 실패 tree를 재검증했다. 재계산 analysis가 기존 전체 JSON과 일치한다. H−D Prefill−29.190833ms지만2승4패/중앙값+10.087ms/95%[-106.276945,+47.895279]로 일관된 개선 아님. D/H는 C보다 Prefill6/6 느리다. callback lifetime 계수를 Prefill 실행 비용으로 환산하지 않았다.
- 서버 argv/통합 DSO hash/모델/fixture/출력/mask/worker policy는 공통이다. 실제 env 값·nice/cgroup·시스템 DSO 과거 hash·phase별 주파수/대기는 미기록이다. 내부 FULL Guard와 H probe/제어 비용도 분리되지 않았다. 배경 앱 codex/firefox는 비차단 관측이며 인과 단정 없음.
- 지정된 과거6개 진단의 소스/실패/계약을 읽었다. joint branch13 runtime/wall anchor 미정렬, residence END 실패/후속 verifier 거부, bounds 수정 kernel NOT_RUN, call trace의 추가 로그/동기화·미봉인 문제를 확인했다. 실패 검사를 완화하지 않았다.
- 다음 한 질문은 유효 Prefill 계산 호출자 한 TID의 runnable 재대기가 H에서 C보다 늘어나는지다. C/H ON/OFF 영향과 gap interaction 제안만 만들었고 새 ABI/identity/IPC/READY·Cleanup 연결·시간/설치 계약은 미구현이다. Process CPU Time 누락 상태로 과거 오버헤드 관문 PASS를 선언하지 않는다.
- 명령: python3 new-a-workspace/tools/prefill_loss_audit.py --reference <sealed-H> --campaign <ready> --analysis <analysis.json> --n <preserved-N> --output <new-output>; python3 -m unittest discover -s new-a-workspace/tools -p test_prefill_loss_audit.py -v; python3 -m py_compile new-a-workspace/tools/{prefill_loss_audit,test_prefill_loss_audit}.py. 저장24세션 감사 PASS, 조건 차단/제안6개 테스트와 Python compile PASS. 증거는 원 project state/integration-v2/prefill-loss-audit-20261203/saved-audit-02 및 로그다.
- 디스크는 기존512MiB reserve보다 낮고 새 수집기/권한/봉인/오버헤드가 준비되지 않아 LIVE_DIAGNOSTIC_NOT_READY다. 실제 sudo·설치·load/attach·추론·N 장기 실험0회이며 실행 명령 없음. STRICT_ACCEPTANCE=FAILED/safety_verdict=FAIL/OVERHEAD_REVIEW_REQUIRED 유지. 다음 milestone은 범위·영향 기준 검토 후 별도 소형 관측기 연결 가능성 검증이며 실제 실행 승인을 자동 계승하지 않는다.

## 2026-12-03 — Prefill 호출자 최소 상태 진단 구현·비특권 연결

- 감사 bac01641에서 독립 `diagnostic/new-a-caller-prefill-state` 브랜치를 만들었다. H2a67a7f/Nb7b8cde/원 사용자 checkout과 기존 정상·실패 raw를 보존한다. 기존 CDH24세션/72응답 저장 검증도 다시 통과했다. sudo/install/load/추론/성능/N 장기 캠페인은 모두0회다.
- `tools/integration_v2/caller_state/`의 별도 BPF6프로그램·고정1216B state·native Loader·root broker·Python IPC를 기존 실제 CDH Product/Supervisor/Session/Client에 연결했다. leader caller 한 TID의 유효 Prefill 호출에서만 scheduled residence/WAKE/PREEMPT/REQUEUE/SLEEP/UNKNOWN을 같은 monotonic 시계로 집계한다. 요청 세대/markerless Prefill/첫 Decode/identity·context를 검증하며 scheduler/DSQ/vtime/Guard/H 제어는 변경하지 않았다.
- 호출 길이=6개 서로 겹치지 않는 상태 합을 ns 정수로 검사한다. 불명확한 wake-running, lock 충돌·역행·unknown·열린 호출·잘못된 cookie/순서·ABI·ACK·map/export/정리 실패는 유효 표본이 아니다. 최초 오류/fault를 고정 보존한다. 일관성을 깨지 않는 OUT/IN 완전 누락은 검출 불가라는 반례와 RCU/globalFD 검증 한계를 명시했다.
- 최종 비특권17개 검사(실제 C2000합법 상태열 포함)는 native 초기화·직렬화·pidfd·실제 H lifecycle/Client·HTTP503→200·공식 CLI·기존 supervisor 연결을 통과했다. 커널 전달/특권과 LLM만 대역이며 실제 verifier 성공 주장이 아니다. ACK 누락/EOF·조기종료/SIGINT/마감/export 오류·첫+정리 오류·정상 STOP/FD·완료 raw 재개 무덮어쓰기·실패 다음 방문 차단을 확인했다. 기존 CDH25, portable22, offline12, shell/Python 구문도 PASS다.
- 첫 CDH 재검증1개 실패는 새 sparse worktree에 ignored state 디렉터리가 없었기 때문이다. 로그를 보존하고 디렉터리만 준비한 뒤25개 PASS를 확인했다. 제품 코드/검사를 완화하지 않았다. 최종 CPS17 및 CDH25 raw와 로그는 원 checkout의 state/integration-v2/caller-prefill-state-20261203/ 아래 보존한다.
- Clang BPF/native Werror·libbpf open-only·실제 ELF BTF 전체 offset·프로그램/맵 목록·visudo 문법 PASS_NOT_VERIFIER다. 소스/BTF 시작~종료 hash를 봉인했다. collector→broker→rule→receipt→manifest 순서이며 자기참조 hash 없음, installer는 held manifest/input FD hash와 root 소유 사본을 검증한다. 제한된 native `sudo -k -n`만 허용하고 기존 H/CDH 설치 자산은 재사용한다. 실제 설치/캐시 없는 권한은 NOT_RUN이다.
- `cps-single`은 H_ON1방문(warmup2/measured1) 후 종료한다. 별도 실제 단일 raw 검토와 영향 기준 승인 전에는 비교를 시작하지 않는다. 비교는 C/H OFF/ON 기능8+4블록16방문, 위치 균형과 기존600+390/420/480/5400/32400 한도를 유지하며 별도10800초 누적 상한을 둔다. Process CPU/Migration NOT_AVAILABLE, time-only 영향 기준은 제안/HOLD다.
- 빌드는 tmpfs에서 수행했다. 모델/서버 추가복사0, 영구 설치6파일1291764B(4096반올림1306624B)만 준비했다. 실제 free는592MiB 실행 최소보다 낮아 **BLOCKED_DISK**, 공식 실행 준비 PASS가 아니다. 전원·온도 기준을 변경하거나 사용자 데이터를 삭제하지 않았다. 고정 single-terminal wrapper의 --check 결과와 정확한 free/부족량은 로컬 readiness.json에 남긴다.
- 명령·상태 정의·권한·회계·범위·제한은 `NEW_A_CALLER_PREFILL_STATE_DIAGNOSTIC.ko.md`, 작은 공유용 정적/비특권 근거는 `NEW_A_CALLER_PREFILL_STATE_VALIDATION.json`을 따른다. 실제 kernel checkpoint는 사용자 수동 단일 실행으로 남긴다. STRICT_ACCEPTANCE=FAILED/safety_verdict=FAIL/OVERHEAD_REVIEW_REQUIRED 유지. 다음 milestone은 공간/공식 preflight 해결 뒤 별도 승인된 H 단일 진단 결과 검토이며 ON/OFF 자동 확대나 merge는 하지 않는다.

## 2026-12-03 — 호출자 진단 관리자 설치 Git ownership 실패 수정

- 실제 console.I74PrfK7의 최초 경로는 root assets.install→사용자용 verify→server_contract→verify_build→source_inputs→git HEAD다. 사용자 소유 H worktree를 root가 조회해128로 거부됐다. 설치 폴더/규칙 모두 부재, attempts/successes0, segments0으로 설치/Loader/요청 미시작이다. 이전 raw/봉인을 유지한다.
- 사용자 Git/source provenance와 관리자 승인 manifest/payload/root asset 검증을 분리했다. stdlib-only admin_install은 Git/사용자 모듈을 import/호출하지 않는다. env-i/Python-I bootstrap은 승인된 installer bytes를 held FD에서 해시 확인 후 재개방 없이 실행한다. 최초 manifest hash를 root까지 전달하며 바뀐 manifest를 재해시해 새 승인으로 취급하지 않는다. source 검증은 사용자 단계와 설치 후 공식 검사에 유지한다.
- 독립 관리자 검증은 실제 root H/CDH 영수증/자산·alias·빌드 identity·kernel/BTF/boot·ABI·ELF·정확한 고정 규칙·visudo·payload hash/권한을 확인한다. held bytes 배타적 복사와 root 소유 재검산 후 규칙을 활성화하며 부분/중복 설치를 덮어쓰지 않는다. staging0644/0755를 명시했다. Git 전역 예외/chown/광범위 환경·NOPASSWD는 추가하지 않았다. 기존 H/CDH/native broker 관리 경로도 감사했고 해당 source receipt는 변경하지 않았다.
- 실제 Git test-owner 입력으로 동일 소스에서 dubious ownership/128을 재현하고, 같은 정리 환경/-I 아래 실제 관리자 read/검증/visudo·IPC·제품 순서를 연결했다. privileged destination writes/소유권과 kernel/LLM만 명시적으로 대역이다. bootstrap의 실제 root 권한 거부도 확인했다. 변조/교체·부분/중복·실패 뒤 다음 방문 차단을 공식 cps-test에 통합해22개 PASS, 기존 portable22/offline12/문법 PASS다. 개발 중 권한/대역 오류 기록을 보존했다. 실제 root 성공으로 표현하지 않는다.
- 새 schema2/namespace/commit에 맞춘 별도 ready 경로를 만들고 옛 setup3.588초를 새 ledger에 계승한다. collector.c/collector.bpf.c/core.h/broker.c 및 H 알고리즘은 b8dceca와 byte 동일하다. 모델/서버 복사·실제 sudo/설치/load/추론0회. 새 실제 관리자 실행·설치 후 공식 검사/권한/verifier/관측 품질은 NOT_RUN이다. 상세는 NEW_A_CALLER_ADMIN_INSTALL_REPAIR.ko.md; STRICT FAILED/safety FAIL/OVERHEAD REVIEW/HOLD 유지. 다음 milestone은 사용자 단일 터미널 수동 체크포인트다.

## 2026-12-03 — 호출자 비교 block-3-H_ON 무출력70 감사와 유한 재개

- 실제 sudo proxy70/tee0, controller 미시작을 확인했다. 기존 CDH broker의 설치 수명 quota42는 auth probe에서 검사하지 않고 execute에서 메시지 없이 거부한다. 같은 설치의 과거24+단일1+현재17을 각각 공식 raw로 재검증해42 입장을 확인했다. protected quota 직접 스냅샷/원 분기 PC는 비특권으로 미확인이고 인증/verifier/온도 실패로 재분류하지 않았다.
- 기존 ledger/실패/17개 방문/H/N·CPS·CDH·서버 source와 설치 receipt를 그대로 보존했다. 별도 caller_recovery sibling과 amendment로8기능+9성능을 유지하며 남은7개만 준비한다. 관리자 관문에서 old quota42/실패 token 부재/old lease를 확인한 경우에만 별도7회·고정정책순서 grant를 설치한다. old quota reset/증가나 원 캠페인42시도/12구간/10800초 예산 확대는 없다. 원 CLI --resume은 계속 BLOCKED이고 새 경로는 조건부 RESUME_AVAILABLE이다.
- 실제 구 C quota 분기→무출력70과 새 C→reason/70을 supervisor+tee에 연결했다. 최초 오류·실제 코드·부분 Cleanup·취소 STOP/reap, 공식 raw 유지·7개 순서·완료 skip·실패 이후 차단·분석 schema를 검증했다. 새14회귀 PASS와 기존22회귀 PASS, native Werror/visudo/인자 제한 검증을 완료했다. 초기 설치 테스트 fixture는 이미 설치된 상태라 테스트 프로세스에서 미설치 전제만 분리했고 기존 제품/test source receipt는 수정하지 않았다.
- 실패 PID/owner·token socket 부재와 disabled를 확인했다. root /proc 일부와 global BPF links/FD는 NOT_VERIFIED다. 실제 sudo/설치/권한/BPF/추론/성능은0회, 새 root admission/재개는 NOT_RUN이다. 기존 cleanup null/실패를 PASS로 바꾸지 않았다. 다음 milestone은 사용자 한 터미널 명령의 root admission 체크포인트다.
- 명령/계약/검증/차단 조건은 NEW_A_CALLER_QUOTA_RECOVERY.ko.md와 작은 validation JSON을 따른다. block3의 중단 간격을 숨기지 않으며 불완전 비교/계측 영향/병목 판정은 HOLD다. STRICT FAILED/safety FAIL/OVERHEAD REVIEW를 유지한다. raw·모델·native payload·개인 sudoers는 커밋하지 않는다.

- 공식 --check가 새 재개 코드의 staging/root 경로 혼동을 owner 검사로 차단했다. 사용자 native staging 경로와 설치 manifest 동일 SHA를 amendment에 명시해 수정했고 role 회귀를 추가했다. 첫 ready 봉인/콘솔을 유지하고 별도 ready-v2를 준비했다.

- 정상 Linux Guard STOP도 새 token의 broker로 보내도록 controller adapter를 연결했다. 새 세션에서 C/H OFF/ON 4개 실제 사용자 공간 startup/HTTP/native H·observer IPC/STOP/Cleanup을 추가 검증했다. 최종 ready-v3 봉인은 정책·측정 코드 불변/기존 raw 재검증을 유지하며 root/커널/LLM만 대역이다.

- 최종 a8e92cc 코드·ready-v3에서 공식 비특권 --check가 CGR_OFFICIAL_PREFLIGHT_PASS_NO_LOAD, cli0/tee0으로 통과했다. 원본17개/자산/사용자 staging·설치 역할/현재 호스트를 검증했으며 root admission/실제 재개는 NOT_RUN이다.

## 2026-12-03 — 완료된 caller OFF/ON 저장 증거 감사·처리량 승패 정정

- 원래9ebdbcf의 기능8/성능9와 continuation010ada7의 성능7을 각각 원 계약/complete seal/역사적 source/설치 receipt로 검증했다. 총24성공/25시도·HTTP72, 원래 preload 실패는 제외하고 보존했다. 기존 분석 전체를 당시 코드와16개 연결 raw로 정확히 재현했고 원시/원장/기존 분석 tree는 불변이다. 새 sudo/설치/BPF/추론/재측정은0회다.
- paired가 모든 음수를 승으로 처리한 오류를 수정했다. 처리량 H−C 양수가 승이고 시간은 음수가 승이다. Prefill ON/OFF 4승은 각각0승4패로 정정된다. Decode 집계2/2는 같지만 승리 블록 방향이 바뀐다. 영향/interaction/상태는 승패 대신 음/0/양을 출력하고 reporting_schema2에서 중립 wins/ties/losses=null이다. 평균·중앙값·CI·LOO39그룹과 HOLD 기준은 그대로다. Markdown에 빠졌던 상태 요약과 별도 호출별/ordinal별 n4/합계 표·정수ns CSV도 출력했다.
- 측정 ON16호출·성능warmup32·기능24호출을 분리하고 모든72호출의 정확한 ns 회계/unknown0/오류0/경계clip을 검산했다. ON H−C runnable평균+99.227ms(4/4 증가), wake+132.702ms이나 전체nonexecution은−95.040ms다. RUN체류+421.876ms를 CPU/callback 비용으로 해석하지 않았다. caller한TID/전체워커아님/영향HOLD/숨은완전이벤트누락 한계 유지.
- 14개 영향 세부조건이 모두 실패한다. block3의 이전EXIT→새START 간격29227.989초, power설정 동일/기록throttle증가0이나 실제env값·nice·시스템DSO 과거SHA·phase별주파수는 미기록이다. codex/firefox 존재 기록은 비차단·시각/visit직접binding 없음이며 인과 단정하지 않는다. block3제외는 사후 민감도만이며 주결과 대체가 아니다.
- 실제 설치 BPF객체의 disassembly와 소스로 globalTP의 필터 전 configlookup, noncaller cookie/state조회, Decode/inactive probe, nativepoll/identity, 요청경계 snapshot/export를 확인했다. STOP/최종내보내기는 요청clock밖이다. 정적helper나 ON−OFF를 순수 비용으로 환산하지 않았다. 선택은 다: 병목 미확정으로 추가 후보/수집기/장기 실험 보류다. H/N과 정책·수집기 소스/자산을 보존했다.
- 분석/출력 보호 회귀4개 및 기존offline군을 CI에 연결했다. 공유 보고서는 NEW_A_CALLER_ON_OFF_COMPLETED_AUDIT.ko.md와 작은 validation JSON, 비공개 산출물은 원 checkout caller-prefill-state-20261203/completed-review-20261203-report/다. 기존 봉인 계약을 새 분석 소스로 재봉인하지 않았고 향후실행은 별도계약이 필요하다. STRICT FAILED/safety FAIL/OVERHEAD REVIEW/HOLD 유지. Draft PR을 갱신하며 자동 merge하지 않는다.

- 최종 새4회귀 포함 offline16개·portable22개·Python 구문/공백 검사가 PASS다. 필요한 추가정보/부담은 별도 Runtime Statistics 계약과 영향 검증, 전체 워커 identity/event 확장, collector 실제 CPU 간섭 교정이며 현재 준비/실행하지 않는다. 기존 실행기 source/HEAD 봉인을 새 분석으로 몰래 갱신하지 않았다.

## 2026-12-03 — Independent NEW_A policy directions (preparation only)

- Preserved shared H/N, root dirty worktree and completed CDH/caller evidence.
- Reviewed CPU selection, queue order, quantum, common callback costs, and configuration; implemented independent H_SHARED_FIFO and H_RANDOM_TIER_START. Preserved/blocked H_QUANTUM_5MS after finding an unverified core20ms refill/accounting assumption. No kernel/LLM measurement or performance claim.
- Actual BPF/Loader/native broker builds and open-only state/program/PARTIAL checks; real callback differential tests and whole Loader initialization/identity/IPC with explicit kernel/LLM doubles.
- One-terminal finite staged plan: 8 functional +16 exploration, at most9 expansion +18 held-out visits; fixed screening and six-pair Student t acceptance; separate samples. New immutable51-admission namespace, old quotas untouched. Existing deadlines/cooling/Guard retained.
- Commands: `PYTHONPATH=new-a-workspace/tools/integration_v2:new-a-workspace/tools python3 -m policy_research.cli --help`; native tests via `policy_research.tests --stage ... --output ...`; portable gates via `policy_research.offline_tests`; official read-only preflight via `scripts/new-a-policy-research.sh --protocol ... --check` inside new-a-workspace.
- Root install is isolated/Git-free held-byte validation. Actual install/cache-free admission/verifier/attach/inference/performance remain NOT_RUN. CPU time/migrations unavailable as common C/H metrics. Historical strict/safety/overhead verdicts unchanged.
- Report: `new-a-workspace/docs/NEW_A_POLICY_DIRECTIONS_RESEARCH.ko.md`. Next milestone is the user-run sealed functional gate; any failed visit stops later work, preserved complete results require explicit verified-boundary resume.
- Final source implementation8089f8e: F/R build +18 complete nonprivileged regressions passed; original H116/CDH25 passed. Official full --check returned H_PREFLIGHT_PASS_NO_LOAD + RESEARCH_NONPRIVILEGED_PREFLIGHT_PASS with cli=0/tee=0; ordinary Codex/Firefox advisory did not block. Re-seal a fresh protocol after this documentation-only receipt commit; reuse exact approved native assets, no kernel execution.


## 2026-12-03 — Research broker owned-visit lifecycle repair

- Audited installed e4b6d207 broker/receipt/generated line84 and saved first Linux functional failure. The active C Guard legitimately held its admission flock; Session.validate called status as a second new admission. Reproduced the exact historical C plus historical Python validation under actual Supervisor/official CLI; no server/request started. Old ready tree/ledger/raw and quota remain untouched; current protected quota/lock require foreground admin verification.
- Added separate installation probe, exclusive new-admission status, and read-only owned visit validation bound to token/policy/owner start/broker executable+start/pidfd/actual fdinfo FLOCK/reservation/RUNNING state. Four request-boundary receipts are raw-audited. End-record failure remains nonzero. All guards/identity/partial switch, F/R BPF and Loaders, measurement clocks and screening remain unchanged.
- New lifecycle evidence runs actual generated C broker + actual full H-family Loader + Supervisor + official CLI/HTTP/control IPC with root/kernel/LLM doubles only. Historical PRODUCT_REQUEST70 reproduction; C/H/F/R each twice with warmup2/measured1; quota once per visit; foreign admission, invalid identity/token/partial/quota, migration conditions, Loader/HTTP failure and Ctrl+C. 16 lifecycle +18 policy/admin/connected +7 offline +25 CDH regressions PASS; AST request-clock equivalence PASS. No real sudo/install/attach/LLM.
- Formal replacement instead of editing original ledger: zero reusable successes, old reserved1 and elapsed26.987485452962574s/segment1 carried. New namespace limit52/initial1 admits unchanged51 future slots; old namespace counter is not reset. Root installer must independently lock old namespace and prove exact quota1 + saved identity ended, otherwise blocks. Exact original F/R native bytes are reused via protected hardlinks; no model/server copy.
- Report NEW_A_BROKER_VISIT_LIFECYCLE_REPAIR.ko.md; local evidence policy-directions-20261203/broker-lifecycle-repair-20261203/. Commands: policy_research.lifecycle_tests --old-stage ../approved-assets --output NEW; policy_research.tests --stage NEW_STAGE --output NEW; policy_research.offline_tests; cdh.cli cdh-test. Next milestone: clean committed source -> fresh repair-build/prepare -> official --check -> operator's single-terminal administrator/kernel checkpoint. Live root lease/verifier/attach/inference NOT_RUN; global links/FDs NOT_VERIFIED. Historical strict/safety/overhead verdicts unchanged.

- Implementation e333ff6 clean source: final sealed-assets native build/visudo static PASS, exact F/R native bytes reused. Official reviewed-preflight --check returned H_PREFLIGHT_PASS_NO_LOAD + RESEARCH_NONPRIVILEGED_PREFLIGHT_PASS, cli0/tee0; ordinary Codex/Firefox advisory did not block. This receipt-only commit is followed by a fresh final ready protocol bound to its HEAD and a repeated --check; no old seal mutation. Administrator install/live reservation/verifier/attach/inference remain NOT_RUN.


## 2026-12-03 — Generated/install/native admission binding repair

- Installed bbbf9237 + generated C line122 matched. repair generator relocated CDH_ROOT but retained the old /etc sudoers CDH_RULE, while manifest/FINAL seal referred to the new rule hash. The old root-global rule is597bytes versus726bytes new; live global content hash/root quota are unreadable without privilege. A status precondition failure precedes admission/lock/quota access: ledger has no visits; added admissions0 and carried1 only. Both prior failure trees/counters remain preserved.
- Rebind ROOT/RULE/LIMIT/INITIAL macros independently. New native ELF research_bind is independently parsed against approved manifest by user + Git-free held-byte root validation. Typed first-fault diagnostics identify UID/scheduler/kernel/boot/asset/final-rule SHA expected/observed. No H/F/R policy/Guard/clock/selection change.
- Actual admin installer writes all final state, activates scoped rule, then runs installed native status with exact clean env. It checks used/limit/remaining, unchanged quota and released lock; root installation-check PASS is required before installation-success and installed validation. Runtime status failure/timeout preserves result and cleanup errors and stops.
- install_tests uses actual old/current installer + actual C + Supervisor/CLI/Loader/control processes: exact old install-success -> NATIVE_PRECONDITION line122 errno0 reproduced; fresh and carried1 installs -> C/H/F/R each warmup2/measured1, once-per-visit consumption and external/owner/tamper/partial/exhausted rejection. Post-install bad SUDO_UID produces actual70/FAIL, no successful installation. Root destination/ownership, kernel and LLM are explicit doubles; actual file generation/SHA/flock/quota are not mocked.
- Tests: install5 + lifecycle16 + policy/admin/connected19 + offline8 + CDH25; strict generated-native build/visudo/static binding. New separate schema3 replacement keeps limit52/initial1/future51 and38.833074162947014 seconds/segment1, no further quota increase. Foreground admin must verify original consumed namespace and the never-entered latest install's exact quota1/free lock/no visits. Existing install is never overwritten.
- Report NEW_A_BROKER_INSTALL_CONTRACT_REPAIR.ko.md; evidence broker-install-contract-repair-20261203/. Next: commit source, fresh sealed-assets/protocol, official --check, manual one-terminal administrator/kernel checkpoint. Actual sudo/install/verifier/attach/LLM NOT_RUN; global links/FD and protected current quota/lock NOT_VERIFIED. Historical strict/safety/overhead verdicts unchanged.

- b4ff23b clean-source sealed-assets: actual compiled paths/budget binding + strict native build/visudo PASS. reviewed-preflight official --check H_PREFLIGHT_PASS_NO_LOAD / RESEARCH_NONPRIVILEGED_PREFLIGHT_PASS, cli0/tee0. Prepared root is not installed. Manifest/broker/installer hashes recorded in NEW_A_BROKER_INSTALL_CONTRACT_VALIDATION.json. Receipt-only commit is followed by fresh final ready + --check; actual root postinstall checkpoint/verifier/attach/inference remain NOT_RUN.


## 2026-12-04 — Independent valid-Prefill selection study

- Preserved old research77381b2 worktree/branch, shared H2a67a7f, N and dirty user root. New research/new-a-prefill-selection worktree. Revalidated all24 old functional/explore raw visits with old official source; regenerated analysis exactly equals saved JSON and winner=None. No old sample pooled, old ready tree unchanged.
- Old R changes tier start PRNG in all phases; Prefill4/4 wins accompanies Decode/completion4/4 losses. Implemented separate P(valid Prefill PRNG) and T(valid Prefill stateless lifetime/request-generation hash). H's previous-E X first, P→E→SMT tier order, live masks/atomic claims/default, queues/vtime/slice/Guard and control ABI remain. Known same-call counts fault closes local feature snapshot, errors preserved. T doesn't cache state/force CPU pinning; H already has stable PID starts, T is a mapping control with unproved benefit.
- BTF4-arg default helper + related Ubuntu exact-ABI ext_idle.c source inspected. WAKE_SYNC waker path means is_idle=true is not universal test-and-clear evidence. Exact running HWE source identity unavailable; helper candidate blocked, not falsely declared unsupported. No B arm/kernel probing. No Q/L/FIFO/N/slice mix.
- Existing fixed broker F/R slots carry new named P/T profiles under sealed study ID, aliases, source/object SHA, config/ready/log/analysis; wrong old name/study rejected. New schedule hash/actual orders/definitions bound. Current SELECT-only ELF changes, same12 programs/state/probes/PARTIAL8. H/Rall/P/T selector slots377/379/422/480, conditional sites55/55/58/66; no cost inference.
- Actual selectors + h_state48000 differential cases/boundary/lifetime/map fault/race/phase generation/STOP; real Loader/CLI/Supervisor/control lifecycle16, actual installer-produced state/native5, policy/admin/connected21, portable9, CDH25 regressions. Kernel/authority/LLM doubles only; actual sudo/install/verifier/attach/LLM/performance NOT_RUN. Native policy and Loader builds/static/open-only checks passed. No server/model copies.
- New independent grant51/initial0 (8func+16explore+conditional9expand+18confirm); old counters untouched. Prefill and completion must pass fixed repeatability/LOO screens, Decode2% exploration screen not equivalence, complete6-pair held-out t95/5-win/LOO acceptance. Tie P before T. Existing600+390/5400/32400/20/time/temp/power/cleanup unchanged. Old completed-segment average169.538611s yields maximum~144.11min, no guarantee against9h limit.
- Report NEW_A_PREFILL_SELECTION_RESEARCH.ko.md, source evidence prefill-study.json, private state policy-directions-20261203/prefill-selection-20261204/. Commands via existing new-a-policy-research.sh and fresh protocol; final official --check after clean commit. New Draft PR, no automatic merge/default replacement. Historical strict FAILED/safety FAIL/OVERHEAD REVIEW retained.

- Final milestone receipt: code6540fd4 built sealed-assets, official NONPRIVILEGED_PREFLIGHT_PASS (cli0/tee0); sealed actual Loader/CLI21, lifecycle16, actual installer/native5 all PASS, portable9/commonCDH25 and 48000 selector/state differentials PASS. Recorded payload 2825273bytes and mandatory794820608bytes/shortfall0. Validation JSON added, final documentation-only HEAD will be freshly sealed as ready; no privileged operation performed.

## P/T installer entry repair (2026-12-04)

- Exact failure reproduced with actual old bootstrap/clean env: admin.py bytes14847 and SHA694b72c6 agree across source/code/doc commits and manifest; source checkout0664 trips mode0022, obscured as bytes-changed. No source/hash drift found. Old ready tree and empty ledger preserved; target root/rule/quota/lock absent, no visit/LLM started.
- Added deterministic0644 installer snapshot before manifest/protocol seal, same actual held-byte bootstrap for --check/install, clean-env preflight, separated diagnostic predicates. Root Git/safe.directory/sudoers widening not used. Installer body/policy/Loader/broker/measurement/selection unchanged; formal never-entered repair reuses same native payload/namespace51-initial0, no counters reset.
- Actual runner argv -> isolated Python/real bootstrap -> actual admin install/real generated native status tests added (only authority/destinations/kernel/LLM doubled); original0664, tamper/path/manifest, snapshot repeatability, failure barrier, C/H/P/T connected lifecycle cases. Final regression/build/preflight receipts and manual kernel checkpoint in NEW_A_PREFILL_SELECTION_INSTALLER_REPAIR.ko.md. Actual sudo/install/verifier/attach/inference NOT_RUN.

- Final a96f2a0 assets twice generated: installer/entry/native bytes and refs identical; only preserved provenance path differs. Sealed actual runner->isolated bootstrap->admin->native5, Loader21, install5, lifecycle16, portable9 PASS. Official --check plus exact clean-env installer validate rc0, cli0/tee0. Old failure23-file tree unchanged; final proof JSON added, documentation-only HEAD will receive fresh ready. Actual privileged execution remains NOT_RUN.

## First-call Prefill fixed-hash research — implementation milestone (2026-12-04)

- Parent research/new-a-prefill-selection7a8d4f1 is clean/preserved; original root user dirt and shared H/N unchanged. Official raw51 visits and explore/expand/confirm recalculation equal saved results, retained under first-prefill-hash-20261204/parent-audit.*. Parent T Prefill -67.75ms6wins but Decode+74.987333ms1win/5loss and completion+7.019509ms3/3 remains not accepted.
- Direction1 NO_CANDIDATE: actual parent hash/lifetime read already gated on valid Prefill and X failure; Decode/inactive read/effect traces match H. Extra static branch/layout cost does not establish75ms cause.
- Added independent first-call fixed-hash: derived/pinned actual h_enter uses existing request_prefill_enters under original lock; first flag in free gate bit62 is published by SAME CAS. No new map/struct field/wire ABI; explicit policy-private gate encoding. Canonical gate stripped of tag gives exact parent hash for first call; later Prefill retains H X+PID tiers. Return/error/ARM clear through existing gate logic. Overflow fails closed.
- Development BPF/Loader/native build/static-open PASS: unchanged parent T executable functions/relative relocations; new candidate changes select_cpu and decode-entry probe only. No root/kernel/LLM/performance run. Shared/Local DSQ,20ms,vtime,Guard/control unchanged.
- New fixed plan8func+16explore+conditional32confirm = new independent finite56/initial0; prior ledger51used/live protected quota NOT_VERIFIED. Same600+390/5400/32400/20 budgets. Full final regression and manual checkpoint commands to follow after sealing.

- Function30000 differential cases (first hash vs parent T, later/Decode vs H, logical read/claim/DSQ traces) and ordinal/state/error cases PASS. Real Loader/CLI21, installer/native5, exact isolated installer entry56-quota5, lifecycle16 incl new-candidate cancellation/tag receipts, portable9, common H116, common CDH25 PASS. CDH test initially lacked ignored state directory in new worktree; normal state setup resolved without common-code/safety changes, failed log preserved. Semantic CO-RE relocation comparison added; final clean build/check remains checkpoint.

- Final ac4228a sealed build and official --check/isolated installer validate PASS cli0/tee0; final Loader21/entry56-quota5 plus related suites PASS. Validation receipt includes exact object/Loader/server/BTF SHA,400byte ABI/private-bit62 gate metadata, no extra maps. Parent settings/throttle/effective identical; transient temp/frequency differ. Root free 3275235328 / mandatory805306368bytes / shortfall0; manual full experiment remains NOT_RUN. Final documentation-only HEAD to be sealed in ready.

### 2026-12-04 — First-call Prefill verifier structure repair

- Audited exact failed installed/staged F SHA and full verifier log:510 static slots vs1000001 cumulative inspections; E-tier cyclic-scan state expansion, actual load -7. Server/request never started; no auth/thermal reclassification.
- Independent repair branch; preserved original H/T/F evidence and user tree. Same first-call gate/entry ABI; split tier start calculation from noinline two-range scan preserving full1024 cyclic order, live mask checks and idle claim effects. Built actual BPF/Loaders/broker; F select370 + scanner88 slots, unchanged nonselect/probe/state functions vs failed F, parent T executable unchanged. Actual verifier/attach/inference NOT_RUN.
- Actual failed F/native reference and H/T selector differential30000 cases plus full1024 exhaustion/live mask changes, generation/first-call/state/error/STOP checks PASS. Connected Loader/official CLI22, installer5/isolated entry5, lifecycle16, portable9, commonH116/CDH25 PASS; authority/kernel/LLM are explicit doubles.
- Prior3 valid Audit visits revalidated; F0 requests/performance0. Protected live quota NOT_VERIFIED; saved3 beforeF implies4 after reservation/52remaining. New explicit finite56/initial0 grant in separate namespace; old counters untouched. Prior530.159s/one segment carry into unchanged32400s/20 segments. F audit first, no later visit after failure. Final sealed build/preflight remains milestone before manual kernel checkpoint.

- Final2f2e8b8 sealed assets and official nonprivileged --check PASS cli0/tee0. Same final ELF used in actual Loader/CLI22 and isolated installer/native56-quota5 PASS; no real installation/admission/load/request. New manifest9a0b2d1f / F ELF a8461786; validation JSON records exact hashes, slots, tests and disk. Preserved old ready tree still identical. Documentation-only final HEAD will receive separate ready/protocol seal.
