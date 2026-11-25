# Intel Hybrid topology 기반 자동 자원 설정

2026-11-25, `integration-v2` HEAD `2050ff940a38177405f0b00f858349a39209c65a` 위의
미커밋 Python/셸 변경으로 구현했다. Runtime C/C++, Neutral, Prefill-Pcore 및
기존 실험 evidence는 변경하지 않았다. 새로운 성능 측정·커널 로드는 0회다.

## 선택 규칙

새 resource profile은 `intel-hybrid-auto`다. `--resources auto`도 실제 detector가
`INTEL_HYBRID`로 검증한 경우 이 profile을 선택한다. CPU 모델명은 선택 조건에 쓰지 않는다.

1. 기존 detector가 online, 현재 프로세스 allowed mask, 선택적 `--cpus`의 교집합을
   `usable_cpus`로 확정한다. CPUID, package/die/core ID 및 상호 SMT sibling 관계를 검증한다.
2. `L = len(usable_cpus)`, `P = 사용 가능한 물리 P-core 수`로 계산한다.
3. Decode/compute threads는 `P`, Prefill/batch threads는 `L // 2`다.
4. 모든 P-core에서 허용된 대표 논리 CPU 하나씩 선택한다. 추가로 필요한
   `L // 2 - P`개의 CPU는 서로 다른 E-core에서 선택한다.
5. E-core 선택에는 기존 검증된 compact L2 선택 함수를 재사용한다. 캐시 정보가
   없으면 기존의 사용 가능한 CPU 번호 정렬 규칙을 사용하며 L2 locality를 주장하지 않는다.
6. affinity에 중복 physical core가 없고 online/allowed 범위 안인지 확인한다.
   cgroup의 보이는 CPU quota와 GGML thread limit도 기존 Runtime 검사로 검증한다.

논리 CPU에는 사용 가능한 SMT sibling도 포함하지만 affinity에는 P-core당 하나만
포함한다. 따라서 SMT가 제한된 환경에서는 기존 제안식 `P + floor(E/2)`와 다를 수 있다.
설정을 억지로 맞추기 위해 batch 수를 줄이거나 P-core를 제외하지 않는다.

다음 경우 fail-closed 처리한다.

- P/E 유형, SMT 관계, topology fingerprint, mask 또는 CPUID 자료가 불확실하거나 모순됨
- 사용 가능한 P-core가 없거나 필요한 E-core 수를 확보할 수 없음.
  P-only cpuset이라도 Hybrid 분류와 SMT가 검증되고 추가 E-core가 필요 없다면
  허용한다. 예를 들어 4P의 SMT 논리 CPU 8개만 허용되면 4/4, P 대표 4개를 선택한다.
- `L // 2 < P`, 필요한 E-core 부족, GGML 한도 초과, 보이는 cgroup quota 초과
- Runtime policy·pool·transport·역할 옵션·scheduler 준비 조건이 호환되지 않음

CPU quota는 논리 CPU 개수로 간주하지 않는다. 예를 들어 allowed CPU가 16개지만
quota가 4 core인 경우 8 batch workers를 조용히 다른 수로 바꾸지 않고 거부한다.
상위 cgroup quota의 전체 관측은 기존 detector의 가시성 제한을 따른다.

## 기존 설정과의 호환성

| 요청 | 처리 |
| --- | --- |
| AMD `auto` | 기존 선택·quota/controller 분기를 그대로 유지 |
| `amd-5-6` | 기존 5/6 유지; research profile의 pressure 기본값 유지 |
| Intel Hybrid `auto` | 새 `intel-hybrid-auto` 선택 |
| `intel-hybrid-auto` | 검증된 Intel Hybrid에서만 사용; 기본 policy는 phase-fixed |
| `intel-4-8` | 기존 4P 및 E≥4 검사와 4/8 설정 유지 |
| `intel-fixed6` | 기존 5/6, six physical representatives, fixed6 유지 |
| 일반 Intel `auto` | 기존 동종 Intel 분기 유지; Hybrid 공식을 적용하지 않음 |
| `physical` | 기존 명시적 물리 representative 설정 유지 |

명시적인 profile을 auto로 덮어쓰지 않는다. 기존 Intel Hybrid auto의 5/6/fixed6
동작이 필요한 경우 `--resources intel-fixed6`를 사용한다. 새 auto의 기본 policy는
`phase-fixed`이므로 과거 auto와 resource-only 비교라고 주장할 수 없다.

legacy `pressure`/`fixed5`/`fixed6`는 기존 5/6·6 CPU 계약을 그대로 검사한다.
현재 i5의 auto 4/8에서 이 정책들을 명시하면 거부한다. `adaptive`는 기존 임계값과
cohort/min-prefill 설정이 필요하며 자동으로 새 tuning을 수행하지 않는다.
`head64`/m4의 기존 native 6/6 계약도 유지한다. 이 특수 경로에 일반 Hybrid auto를
강제로 적용하지 않으며 호환되지 않는 설정은 기존 guard가 거부한다.

HTTP threads는 기존 8, parallel slots도 기존 8이다. batch가 10·12·16이 되어도
둘을 그 값으로 바꾸지 않는다. 기존 standalone topology `recommend` 명령의
연구용 HTTP=2 제안과 Runtime의 HTTP=8을 구분해야 한다.

## Runtime 전달과 검증

`profiles.hybrid_auto()` → `runtime.resolve()` → 기존 policy/ISA/quota 검사 →
`configuration_contract()` → `run_cohort()` → `verify_effective()`/`verify_loaded()`
경로를 사용한다. effective JSON의 `resource_selection`에 공식, 사용 가능한 논리
CPU 수, P/E 수와 E-core 선택 규칙을 기록한다.

기존 placement launcher와 measurement CLI도 `intel-hybrid-auto`를 받는다.
portable protocol은 해결된 profile과 같은 contract를 각 doctor/prepare/run에
전달한다. 자동 profile의 논리 CPU 수·P/E 수·thread/affinity가 바뀌면 중단한다.
과거 explicit profile contract에는 새 metadata를 덧붙이지 않는다.

실제 서버 명령은 계산 결과를 `--threads`, `--threads-batch`, `taskset -c`에 전달한다.
기존 startup 로그의 generation/batch, 실제 worker TID affinity·scheduling policy,
로드 DSO, state transport 검사는 유지된다. Neutral/Prefill-Pcore의 P representative
wire encoding도 가상 4개 topology에서 검사했다. 커널 attach는 수행하지 않았다.

## 현재 i5-1240P 결과

실제 `doctor --resources auto`와 `doctor --resources intel-hybrid-auto`는 run ID를
제외한 전체 effective 설정이 같았다.

```text
Online / process allowed CPUs: 0-15
Usable logical processors: 16
Physical P/E cores: 4 / 8
Decode / Prefill threads: 4 / 8
P representatives: 0,2,4,6
Selected E cores: 8,9,10,11
Affinity: 0,2,4,6,8,9,10,11
HTTP / Parallel: 8 / 8
Profile / Policy: unified-conservative / phase-fixed
Backend / Pool / Transport: openmp / roles / state
Mixed Prefill: off
```

계산 결과는 기존 explicit `intel-4-8`의 threads, affinity, policy, pool, transport와 일치한다.
`intel-fixed6`의 실제 host doctor도 기존 5/6을 유지했다.

실제 host에서 discovery를 `1,3,5,7,8,9,10,11,12,13,14,15`로 제한한 doctor는
L=12, P=4 → 4/6, affinity `1,3,5,7,8,9`를 생성했다. 이는 `--cpus`로
검증 범위를 제한한 것이며 시스템 cpuset 설정은 변경하지 않았다.

## 가상 topology 테스트

아래 값은 성능 수치가 아닌 합성 topology의 설정 계산 결과다.

| Topology | 논리 CPU | Decode | Prefill | 선택 E-core 수 | HTTP / Parallel |
| --- | ---: | ---: | ---: | ---: | --- |
| 4P + 8E | 16 | 4 | 8 | 4 | 8 / 8 |
| 6P + 8E | 20 | 6 | 10 | 4 | 8 / 8 |
| 8P + 8E | 24 | 8 | 12 | 4 | 8 / 8 |
| 8P + 16E | 32 | 8 | 16 | 8 | 8 / 8 |

추가로 SMT 비활성, sibling 일부만 허용, CPU offline, 홀수 logical count,
불연속 CPU ID, P-only 유효 mask, 부족한 physical envelope, P 부재, 미지원 core type, 모순된 SMT,
stale mask/fingerprint, quota 및 policy 불일치를 검사했다.

AMD explicit/auto 5/6, AMD research pressure, AMD quota/controller 분기,
일반 Intel auto 및 기존 두 Intel 명시 profile 회귀 검사를 통과했다.
6P+8E의 실제 launch 생성 함수에서 6/10/8/parallel8 인수를 확인했고,
worker mask/policy drift 거부를 mock으로 검증했다. 서버 프로세스는 생성하지 않았다.

## 명령과 결과 보존

저장소 루트에서 모델 없이 실제 자동 설정을 확인한다.

```bash
bash new-a-workspace/scripts/integration_v2.sh doctor \
  --build-dir new-a-workspace/state/integration-v2/builds/openmp-state-only-c6bf6455adfb \
  --resources auto --profile unified-conservative --pool roles --transport state
```

명시적 자동 profile은 `--resources intel-hybrid-auto`로 선택한다. 추후 Linux 기능
검증 시에는 기존 `run` 명령에도 같은 옵션을 사용한다. 다음 명령은 사용 예이며
이번 작업에서는 실행하지 않았다. 출력 경로는 매번 새 경로여야 한다.

```bash
bash new-a-workspace/scripts/integration_v2.sh run \
  --build-dir new-a-workspace/state/integration-v2/builds/openmp-state-only-c6bf6455adfb \
  --resources intel-hybrid-auto --profile unified-conservative \
  --pool roles --transport state --state-log \
  --model /home/chan/projects/model.gguf --fixtures heldout-1 --tokens 4 \
  --output new-a-workspace/state/integration-v2/hybrid-auto-functional-NEW-ID
```

이번에 실행한 검증:

```text
runtime.py build --reuse ... --backend openmp --markers state-only --jobs 2: PASS
make -j2: PASS
make check: PASS (기존 dependency 관련 skip 2개)
runtime.py test: PASS, topology 53 + serving 22 + integration 24 + portable 2 = 101 tests
doctor: auto, intel-hybrid-auto, intel-4-8, intel-fixed6, 부분 SMT mask 모두 PASS
doctor intel-hybrid-auto --policy fixed6: 기대한 거부(exit 1)
bash -n 및 git diff --check: PASS
```

추가 launch 테스트의 최초 실행에서 누락된 `threading` import를 보완했고 최종 전체
suite는 통과했다. Runtime binary는 기존 sealed build
`246eb8325d9b885d74ab8f8932a3348088e00375f74d0caa51541ba7e99d2630`를 검증해 재사용했다.

감사 evidence는 `new-a-workspace/state/integration-v2/intel-hybrid-auto-validation-20261125/`에 있다.
doctor 출력, 합성 계산 JSON, 빌드·테스트 로그, 기존 작업 diff와 보존 해시가 포함된다.
기존 5/6 36회, 4/8 18회, B0/I 12회 캠페인의 1,456개 파일은 모두 동일하다.
이전 통합 기술보고서 및 이번 수정과 무관한 미커밋 파일들도 변경하지 않았다.

## 수정 파일과 후속 검증

- `tools/integration_v2/topology/new_a_hybrid/profiles.py`: 검증된 topology의 새 공식
- `tools/integration_v2/runtime.py`: profile 해석·기본 선택·contract metadata·CLI
- `scripts/prefill-pcore-smoke.sh`, `experiments/amd-prefill-placement-ac-v1/measure.py`: profile 전달·계약 검증
- `tools/integration_v2/topology/new_a_hybrid/test_hybrid.py`, `tools/integration_v2/test_integration.py`: topology·정책·launch·worker·회귀 검증
- 이 문서와 저장소 `docs/STATUS.md`: 사용법·결과·제한

실제 auto profile로 새 서버를 실행한 worker 검증 및 커널 verifier/attach/정책 활성화는
이번 범위에서 NOT_RUN이다. 향후 각 Intel topology에서 출력 정확성, OpenMP team,
affinity와 정책 활성화를 먼저 확인한 뒤 동일 profile·전원·모델 조건의 성능 실험이 필요하다.
논리 CPU 절반 규칙이 최적 성능을 보장한다는 주장은 하지 않는다. AMD/Intel의 과거
성능 결과를 이 자동 설정 기능의 새 측정 결과로 재해석하지 않는다.
