# NEW_A integration-v2

팀원은 저장소 루트의 `scripts/run-cpu-experiment.sh`로 업데이트와 실험을 한 번에 수행합니다. 개별 빌드·실행은 이 폴더의 `build.sh`와 `run.sh`에서 제공합니다. [모드와 실행 명령](../README.md#intelamd-cpu-실험) CPU 전용 `src/llama`에서 실행 파일과 라이브러리를 함께 빌드하고 소스, 빌드 옵션, ELF 및 실제 로드된 라이브러리를 확인합니다. 기본 수치 경로에는 R의 semantic Prefill reference가 포함됩니다. 모델은 팀에서 배포한 원본 `model.gguf`를 사용합니다.

## CPU 빌드와 확인

개선 NEW_A의 H 정책은 [호출 구간 Prefill gate 안내](docs/NEW_A_PREFILL_GATE.ko.md)에 별도 명시 모드로 연결했다.
`integration_v2.sh h-test/h-build/h-check/h-install/h-prepare/h-run`과 `run.sh --h-prefill-gate`를 사용한다.
CPU·제어된 순차 단일 요청·parallel 1에 한정하며 실제 통합 verifier/attach/추론은 검증 대기다.
기존 모드의 기본 동작과 AMD/Intel 자원 profile은 유지한다.

```bash
model="$HOME/projects/model.gguf"
build_dir=state/integration-v2/builds/portable-openmp
bash scripts/integration_v2.sh test
bash build.sh --build-dir "$build_dir" --backend openmp --jobs 2
bash scripts/integration_v2.sh doctor --build-dir "$build_dir" --profile integrated-runtime-research
bash run.sh --build-dir "$build_dir" --model "$model" --output state/integration-v2/smoke-01 \
  --profile integrated-runtime-research --state-log --fixtures heldout-1
```

`unified-conservative`는 기본 Linux 스케줄러와 보수적인 런타임 구성을 선택합니다. `integrated-runtime-research`는 semantic profile, 역할별 지속 풀, 호스트 자원 정책, state-v2를 조합합니다. `doctor`에서 실제 허용 CPU, worker 수, pool, 전송 방식과 빌드 정체를 확인합니다. 새 작업마다 별도 output 경로를 지정합니다.

- Intel i5-1240P에서 같은 소스를 빌드하고 결과를 수집하는 절차. [Intel handoff](experiments/team-integration-v2/INTEL_HANDOFF.md)
- SSE의 Prefill/Decode/Mixed 및 native CPU의 좁은 head64 진단 조건. [AMD 검증과 재현 명령](experiments/team-integration-v2/amd-local-validation.md)
- 허용된 커널에서 FULL/Lite와 phase-aware Decode handoff를 평가하는 수동 loader 절차. [커널 실행 절차](experiments/team-integration-v2/INTEL_HANDOFF.md#선택된-child의-커널-스케줄러)
- 지원 조합과 최신 검증 범위. [호환성 표](experiments/team-integration-v2/compatibility-matrix.md)

## 동결 실험 재현

이전 캠페인의 자료 위치와 보존 커밋은 실험 목록에 있습니다. [실험 자료](experiments/README.md) 아래 위임 명령은 그 workspace의 기존 run 진입점을 사용합니다.

```bash
bash scripts/historical-frozen.sh "$HOME/projects/new-a-workspace" run --describe
```

예전 Intel 재현은 같은 위임 명령에서 `intel check`를 사용합니다. 새 `run.sh --help`와 `build.sh --help`는 integration-v2의 인수만 표시합니다. 기존 보관 자료는 게시 기준 커밋 `441b3b4`의 README와 `experiments/`에 기록되어 있습니다.
