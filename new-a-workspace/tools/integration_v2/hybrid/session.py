# SPDX-License-Identifier: GPL-2.0
"""Manual loader checkpoint and bounded, authenticated sequential requests."""
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import threading
import time
import uuid

from intel_experiment import MODEL_SHA, guard, read, require, save, sha
import runtime
import scx
from .build import HERE, verify_bundle
from .client import Client, run_request, save_preserving


class HTTPStatusError(RuntimeError):
    def __init__(self, status, method, endpoint, body):
        self.status, self.method, self.endpoint, self.body = status, method, endpoint, body
        super().__init__(f'H HTTP {status} {method} {endpoint}; request not retried; body={body!r}')

    def loading_health(self):
        return (self.status == 503 and self.method == 'GET' and self.endpoint == '/health' and
                self.body == {'error': {'message': 'Loading model', 'type': 'unavailable_error', 'code': 503}})


def optional(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def host(cpus):
    ac = [optional(p / 'online') for p in Path('/sys/class/power_supply').glob('*')
          if optional(p / 'type') == 'Mains']
    require('1' in ac, 'H requires AC mains online')
    temperature = {str(p): int(p.read_text()) / 1000 for hw in Path('/sys/class/hwmon').glob('*')
                   if optional(hw / 'name') == 'coretemp' for p in hw.glob('temp*_input')}
    require(temperature and max(temperature.values()) <= 70, 'H research thermal limit exceeded (70 C) or unreadable')
    throttle = {f'{cpu}/{name}': optional(f'/sys/devices/system/cpu/cpu{cpu}/thermal_throttle/{name}')
                for cpu in cpus for name in ['core_throttle_count', 'package_throttle_count']}
    require(all(v is not None and v.isdecimal() for v in throttle.values()), 'H thermal throttle counters unavailable')
    require(shutil.disk_usage(runtime.WORKSPACE).free >= 512 * 2**20, 'H requires 512 MiB disk reserve')
    return dict(settings=dict(ac=ac, no_turbo=optional('/sys/devices/system/cpu/intel_pstate/no_turbo'),
         cpufreq={str(c): {n: optional(f'/sys/devices/system/cpu/cpu{c}/cpufreq/{n}') for n in
                          ['scaling_governor', 'scaling_min_freq', 'scaling_max_freq', 'energy_performance_preference']}
                  for c in cpus}, power_profile=runtime.run_capture(['powerprofilesctl', 'get'])),
         temperature_c=temperature, throttle=throttle,
         frequency_khz={str(c): optional(f'/sys/devices/system/cpu/cpu{c}/cpufreq/scaling_cur_freq') for c in cpus})


def check_host(now, before):
    require(now['settings'] == before['settings'], 'H power configuration changed')
    require(now['throttle'] == before['throttle'], 'H thermal throttling detected')


def safe_boundary():
    guard()
    require(scx.SCHED_EXT.read_text().strip() == 'disabled', 'H preparation requires sched_ext disabled')
    found = []
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            name = (proc / 'comm').read_text().strip()
            if name.startswith(('llama-server', 'llama-bench', 'stress-ng', 'sysbench', 'llama_scx')) or name == 'loader':
                found.append(proc.name)
        except OSError:
            pass
    require(not found, 'H active server/loader/workload: ' + ','.join(found))


def validate_mode(effective):
    require(effective.get('parallel', 1) == 1 and effective['backend'] == 'openmp' and effective['policy'] == 'phase-fixed' and
            effective['pool'] == 'roles' and effective['transport'] == 'scalar' and
            effective['mixed_prefill'] == 'off' and not effective['role_options'] and
            effective['native_barrier'] == 'not-applicable',
            'H supports CPU OpenMP / phase-fixed / roles / scalar / mixed off only')
    require(effective['topology']['portable_plan']['architecture'] == 'INTEL_HYBRID',
            'H integration functional validation is restricted to detected Intel Hybrid topology')


def prepare(args):
    safe_boundary()
    require(not args.state_log and not args.worker_log and not args.expected_configuration,
            'H does not accept state/worker debug logging or the parallel-8 expected-configuration schema')
    installation = args.installation.resolve(strict=True)
    manifest = verify_bundle(installation)
    require(installation == Path(manifest['install_root']), 'Install H first; a user-writable build is not a privileged runtime')
    for p in [installation, *installation.parents, installation / 'h-manifest.json',
              *[installation / n for n in manifest['files']]]:
        st = p.lstat()
        require(not p.is_symlink() and st.st_uid == 0 and not st.st_mode & 0o022, 'H writable root asset: ' + str(p))
    effective = runtime.resolve(args, manifest['engine'])
    effective.update(parallel=1, scheduler='SCHED_EXT')
    validate_mode(effective)
    require(sha(args.model) == MODEL_SHA, 'H frozen model SHA256 differs')
    require(args.owner_pid > 1 and Path(f'/proc/{args.owner_pid}').stat().st_uid == os.getuid() and
            os.sched_getscheduler(args.owner_pid) == os.SCHED_OTHER, 'H owner must be a live normal-user SCHED_OTHER shell')
    plan = effective['topology']['portable_plan']
    possible, online = plan['snapshot']['possible_cpus'], plan['snapshot']['online_cpus']
    allowed, selected = sorted(os.sched_getaffinity(args.owner_pid)), effective['cpus']
    require(allowed == sorted(os.sched_getaffinity(0)) and set(selected) <= set(allowed), 'H owner allowed mask differs')
    require(set(allowed) & set(online) - set(selected), 'H needs a CPU outside the server mask for control')
    out = args.output.resolve()
    out.mkdir(parents=True, mode=0o700, exist_ok=False)
    tiers = [[c for c in group if c in selected] for group in plan['policy']['tiers']]
    require(tiers[0] and tiers[1] and sorted(sum(tiers, [])) == sorted(selected), 'H requires validated P and E physical tiers')
    (out / 'topology.bin').write_bytes(struct.pack('<5I3072I', 0x4e455741, 1, *map(len, tiers),
                    *[c for tier in tiers for c in tier + [0] * (1024 - len(tier))]))
    (out / 'guard-domain.bin').write_bytes(struct.pack('<6IQ', 0x4e415547, 1, max(possible)+1, len(possible),
                   args.owner_pid, os.getuid(), scx.proc_start(args.owner_pid)) +
                   b''.join(bytes(int(c in group) for c in range(1024)) for group in map(set, [possible, online, allowed, selected])))
    for name in ['topology.bin', 'guard-domain.bin']:
        (out / name).chmod(0o600)
    address = '@newa-h-' + uuid.uuid4().hex
    loader = [str(installation / 'loader'), '--topology', str(out / 'topology.bin'),
              '--diagnostics-output', str(out / 'scheduler-stats.json'), '--phase-uid', str(os.getuid()),
              '--phase-register-socket', address, '--server-exe', str(installation / 'engine/bin/llama-server'),
              '--marker-elf', str(installation / 'engine/bin/libllama-server-impl.so'), '--guard-domain', str(out / 'guard-domain.bin'), '-v']
    command = ['sudo', '/usr/bin/env', '-i', 'PATH=/usr/bin:/bin', '/usr/bin/timeout', '--signal=TERM', '--kill-after=20s', '480s', *loader]
    cp = dict(schema=1, policy='H', installation=str(installation), manifest_sha256=sha(installation / 'h-manifest.json'),
              effective=effective, parallel=1, uid=os.getuid(), owner_pid=args.owner_pid, owner_start=scx.proc_start(args.owner_pid),
              model=str(args.model.resolve()), model_sha256=MODEL_SHA, socket=address, host=host(selected),
              boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
              hashes={n: sha(out / n) for n in ['topology.bin', 'guard-domain.bin']})
    save(out / 'checkpoint.json', cp)
    (out / 'load.sh').write_text('#!/usr/bin/env bash\nset -euo pipefail\n' +
        'test ! -e ' + shlex.quote(str(out / 'loader.log')) + '\n' +
        shlex.join(['python3', '-B', str(Path(runtime.__file__).resolve()), 'h-preflight', '--checkpoint', str(out)]) + '\n' +
        'set +e\n' + shlex.join(command) + ' 2>&1 | tee ' + shlex.quote(str(out / 'loader.log')) + '\n' +
        'statuses=("${PIPESTATUS[@]}")\nprintf "%s\\n" "${statuses[*]}" > ' + shlex.quote(str(out / 'loader-exit.txt')) +
        '\n[[ "${statuses[*]}" == "0 0" ]]\n')
    print('MANUAL_KERNEL_LOAD_CHECKPOINT; no load performed. In terminal A:')
    print('bash ' + shlex.quote(str(out / 'load.sh')))
    print('Then in terminal B: bash new-a-workspace/scripts/integration_v2.sh h-run --checkpoint ' + shlex.quote(str(out)))


def preflight(checkpoint):
    """Last unprivileged boundary before the operator's foreground sudo."""
    safe_boundary()
    out = Path(checkpoint)
    cp = read(out / 'checkpoint.json')
    verify_bundle(Path(cp['installation']))
    validate_mode(cp['effective'])
    require(cp['uid'] == os.getuid() and scx.proc_start(cp['owner_pid']) == cp['owner_start'], 'H owner changed')
    require(cp['boot_id'] == Path('/proc/sys/kernel/random/boot_id').read_text().strip(), 'H boot changed')
    require(sha(Path(cp['installation']) / 'h-manifest.json') == cp['manifest_sha256'] and
            sha(Path(cp['model'])) == cp['model_sha256'], 'H model/installation changed')
    for name, digest in cp['hashes'].items():
        require(sha(out / name) == digest, 'H prepared guard/topology changed')
    check_host(host(cp['effective']['cpus']), cp['host'])
    print('H_PREFLIGHT_PASS_NO_LOAD; foreground authentication may now occur at this disabled boundary')


def worker_proof(pid, effective):
    rows = []
    for path in sorted(Path(f'/proc/{pid}/task').glob('[0-9]*')):
        tid = int(path.name)
        try:
            rows.append(dict(tid=tid, starttime=scx.proc_start(tid), affinity=sorted(os.sched_getaffinity(tid)),
                             policy=os.sched_getscheduler(tid)))
        except ProcessLookupError:
            continue
    require(rows and all(r['affinity'] == sorted(effective['cpus']) and r['policy'] == 7 for r in rows),
            'H worker CPU mask or SCHED_EXT policy differs')
    return rows


def validate_terminal(stats, terminal, generations=3):
    require(stats['hybrid_control'] == terminal and stats['hybrid_links_errors'] == 0 and
            stats['hybrid_links_attached'] == stats['hybrid_links_closed'] == 2, 'H call links/state cleanup differs')
    require(terminal['arms'] == terminal['disarms'] == generations and terminal['stops'] == terminal['stopped'] == 1 and
            not any(terminal[k] for k in ['first_error', 'last_error', 'error_count', 'gate', 'armed', 'call_depth']),
            'H incomplete or poisoned terminal state; D fallback is not a valid H run')
    require(stats['live_monitor']['status'] == 'PASS' and not stats['live_monitor']['failures'] and
            not stats['events_export_error'], 'H FULL Guard failed')
    require(all(not any(row[k] for k in ['mask_violations', 'tracking_failures', 'events_dropped'])
                for row in stats['cpus']), 'H FULL Guard counters failed')
    choices = stats['hybrid_choices']
    require(choices and all(row['decode_x_attempts'] == row['inactive_x_attempts'] == 0 and
            row['prefill_x_successes'] <= row['prefill_x_attempts'] for row in choices), 'H X activation scope differs')
    require(sum(r['prefill_x_attempts'] for r in choices) > 0, 'H policy activation unverified')


class SequentialSession:
    """Only loader attachment is external; this owner controls every request."""
    def __init__(self, checkpoint):
        self.out = Path(checkpoint)
        self.cp = read(self.out / 'checkpoint.json')
        self.root = Path(self.cp['installation'])
        self.effective = self.cp['effective']
        self.deadline = time.monotonic() + 420
        self.process = self.client = self.log = self.connection = None
        self.pid = None
        self.monitor_error = None
        self.halt = threading.Event()
        self.thread = None

    def remaining(self):
        value = self.deadline - time.monotonic()
        require(value > 0, 'H fixed session deadline expired')
        return value

    def validate(self):
        cp = self.cp
        require(os.getuid() == cp['uid'] != 0 and os.sched_getscheduler(0) == os.SCHED_OTHER, 'H controller identity differs')
        require(cp['policy'] == 'H' and cp['parallel'] == 1, 'H does not support concurrent/uncontrolled requests')
        validate_mode(self.effective)
        self.manifest = verify_bundle(self.root)
        require(sha(self.root / 'h-manifest.json') == cp['manifest_sha256'] and sha(Path(cp['model'])) == cp['model_sha256'],
                'H installed engine or model changed')
        require(Path('/proc/sys/kernel/random/boot_id').read_text().strip() == cp['boot_id'] and
                scx.proc_start(cp['owner_pid']) == cp['owner_start'], 'H boot/owner identity changed')
        for name, digest in cp['hashes'].items():
            require(sha(self.out / name) == digest, 'H prepared input changed: ' + name)
        check_host(host(self.effective['cpus']), cp['host'])
        require(scx.SCHED_EXT.read_text().strip() == 'enabled' and
                'waiting for selected child' in (self.out / 'loader.log').read_text() and
                not (self.out / 'loader-exit.txt').exists(), 'H manual loader not ready; inspect verifier/loader logs')

    def start(self):
        self.validate()
        self.log = (self.out / 'server.log').open('x')
        reserve = socket.socket()
        reserve.bind(('127.0.0.1', 0))
        self.port = reserve.getsockname()[1]
        reserve.close()
        token = secrets.token_urlsafe(32)
        self.headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
        e = self.effective
        command = ['taskset', '-c', ','.join(map(str, e['cpus'])), str(self.root / 'llama_scx_child'),
                   '--phase-register-socket', self.cp['socket'], '--', str(self.root / 'engine/bin/llama-server'),
                   '--model', self.cp['model'], '--host', '127.0.0.1', '--port', str(self.port),
                   '--threads', str(e['threads']), '--threads-batch', str(e['batch_threads']),
                   '--threads-http', str(e['threads_http']), '--parallel', '1', '--ctx-size', '8192',
                   '--batch-size', '512', '--ubatch-size', '256', '--n-gpu-layers', '0',
                   '--no-warmup', '--flash-attn', 'on', '--no-ui', '--offline', '--perf',
                   '--no-kv-unified', '--spec-type', 'none', '--server-compute-profile-mode', 'phase',
                   *runtime.mixed_prefill_arguments(e)]
        env = runtime.environment(type('Options', (), {'state_log': False, 'worker_log': False})(), e, self.root / 'engine')
        env['LLAMA_API_KEY'] = token
        save(self.out / 'server-command.json', dict(argv=command, env_keys=sorted(env), secret='EPHEMERAL_NOT_RECORDED'))
        self.process = subprocess.Popen(command, env=env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        self.wait_ready()
        server = dict(pid=self.pid, starttime=scx.proc_start(self.pid), exe=str(self.root / 'engine/bin/llama-server'))
        save(self.out / 'processes.json', dict(server=server, controller_pid=os.getpid()))
        require(Path(f'/proc/{self.pid}/exe').resolve() == Path(server['exe']), 'H server executable differs')
        save(self.out / 'workers-start.json', worker_proof(self.pid, e))
        save(self.out / 'libraries-start.json', self.verify_libraries())
        runtime.verify_effective((self.out / 'server.log').read_text(), e)
        self.client = Client(self.cp['socket'], server, self.out, self.deadline)
        self.thread = threading.Thread(target=self.monitor, daemon=True)
        self.thread.start()

    def wait_ready(self):
        """Observe the reviewed server's startup state; never retry an inference request."""
        with (self.out / 'startup-health.jsonl').open('x') as evidence:
            while True:
                require(self.process.poll() is None, 'H server/registration failed; see server.log and loader.log')
                match = re.search(r'phase_uprobe_registered_tgid=(\d+)', (self.out / 'server.log').read_text())
                if match:
                    pid = int(match[1])
                    require(self.pid in (None, pid), 'H startup registration identity changed')
                    self.pid = pid
                    row = dict(monotonic_ns=time.monotonic_ns(), registered_tgid=pid)
                    try:
                        health = self.http('GET', '/health')
                        require(health == {'status': 'ok'}, 'H unexpected successful health response: ' + repr(health))
                        row.update(status=200, state='READY')
                    except HTTPStatusError as error:
                        row.update(status=error.status, body=error.body, state='LOADING' if error.loading_health() else 'FAILED')
                        evidence.write(json.dumps(row) + '\n'); evidence.flush()
                        if not error.loading_health():
                            raise
                    except ConnectionRefusedError:
                        row.update(state='LISTENER_NOT_READY')
                        evidence.write(json.dumps(row) + '\n'); evidence.flush()
                    else:
                        evidence.write(json.dumps(row) + '\n'); evidence.flush()
                        return
                self.remaining()  # The original session deadline is never extended.
                time.sleep(0.05)

    def verify_libraries(self):
        libraries = []
        paths = set()
        for line in Path(f'/proc/{self.pid}/maps').read_text().splitlines():
            fields = line.split(maxsplit=5)
            if len(fields) == 6 and fields[5].startswith('/') and '.so' in Path(fields[5]).name:
                paths.add(fields[5])
        for name in sorted(paths):
            project = Path(name).name.startswith(('libggml', 'libllama', 'libmtmd'))
            libraries.append(dict(path=name, sha256=sha(Path(name)) if project else None))
        return runtime.verify_loaded(self.root / 'engine', self.manifest['engine'], self.effective,
                                     Path(self.cp['model']), self.pid, libraries)

    def verify_loader(self, terminal):
        log = (self.out / 'loader.log').read_text()
        identities = re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$', log, re.M)
        require(len(identities) == 1, 'H loaded-object identity proof missing or duplicated')
        identity = json.loads(identities[0])
        programs = identity['programs']
        require(identity['policy'] == 'H' and identity['object_sha256'] == self.manifest['files']['h.bpf.o'] and
                len(programs) == len({p['id'] for p in programs}) == len({p['symbol'] for p in programs}) == 12 and
                all(type(p['id']) is int and p['id'] > 0 and p['btf_id'] > 0 for p in programs),
                'H actual loaded object/program IDs differ from the sealed bundle')
        states = re.findall(r'^H_TERMINAL_STATE: (.+)$', log, re.M)
        require(len(states) == 1 and json.loads(states[0]) == terminal, 'H raw terminal state differs from STOP ACK')
        require(re.findall(r'^H_PROBES_READY: .+target=(\d+)$', log, re.M) == [str(self.pid)],
                'H actual call probes target differs')
        require(f'registered tgid={self.pid} uid={self.cp["uid"]}' in log and
                'enabled (partial)' in log and 'disabled (unregistered from user space)' in log,
                'H selected-child registration/partial attach/detach proof missing')
        return identity

    def monitor(self):
        try:
            with (self.out / 'host-samples.jsonl').open('x') as output:
                while not self.halt.is_set():
                    value = host(self.effective['cpus'])
                    check_host(value, self.cp['host'])
                    worker_proof(self.pid, self.effective)
                    output.write(json.dumps(value) + '\n')
                    output.flush()
                    self.halt.wait(1)
        except BaseException as error:
            self.monitor_error = error
            connection = self.connection
            if connection and connection.sock:
                try:
                    connection.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def http(self, method, endpoint, payload=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=min(180, self.remaining()))
        self.connection = connection
        try:
            connection.request(method, endpoint, body=None if payload is None else json.dumps(payload), headers=self.headers)
            response = connection.getresponse()
            data = response.read(16 * 2**20)
            if response.status != 200:
                try:
                    body = json.loads(data)
                except (ValueError, UnicodeError):
                    body = data[:2048].decode(errors='replace')
                raise HTTPStatusError(response.status, method, endpoint, body)
            return json.loads(data)
        finally:
            connection.close()
            self.connection = None

    def request(self, role):
        require(self.monitor_error is None, 'H host monitor failed: ' + repr(self.monitor_error))
        payload = read(HERE / 'frozen-request.json')
        before = time.monotonic_ns()
        def operation():
            start = time.monotonic_ns()
            response = self.http('POST', '/completion', payload)
            wall = time.monotonic_ns() - start
            require(response['tokens_predicted'] == 128 and response['timings']['prompt_n'] == 920 and
                    response['stop_type'] == 'limit' and not response.get('truncated'), 'H frozen output contract differs')
            save(self.out / (role + '-response.json'), response)
            return dict(http_ms=wall / 1e6, response=response)
        result = run_request(self.client, role, operation)
        result['request_with_policy_control_ms'] = (time.monotonic_ns() - before) / 1e6
        save(self.out / (role + '-workers.json'), worker_proof(self.pid, self.effective))
        save(self.out / (role + '-libraries.json'), self.verify_libraries())
        require(self.monitor_error is None, 'H host monitor failed: ' + repr(self.monitor_error))
        return result

    def cleanup(self):
        errors = []
        self.halt.set()
        if self.thread:
            self.thread.join(timeout=3)
            if self.thread.is_alive():
                errors.append('H host monitor did not stop')
        if self.monitor_error is not None:
            errors.append('H host monitor failed: ' + repr(self.monitor_error))
        if self.process:
            if self.process.poll() is None:
                try:
                    if self.pid:
                        os.kill(self.pid, signal.SIGTERM)
                    else:
                        os.killpg(self.process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                errors.append('H server required forced cleanup')
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait(timeout=5)
        # Keep control alive through target exit. STOP already closed the gate;
        # closing EOF first can race /proc teardown with pidfd readiness.
        if self.client:
            self.client.close()
        if self.log:
            self.log.close()
        deadline = time.monotonic() + 15
        while scx.SCHED_EXT.read_text().strip() != 'disabled' and time.monotonic() < deadline:
            time.sleep(0.05)
        if scx.SCHED_EXT.read_text().strip() != 'disabled':
            errors.append('H sched_ext restoration not verified; inspect loader terminal')
        if self.pid and Path(f'/proc/{self.pid}').exists():
            errors.append('H server PID still present; do not retry')
        return errors


def execute(checkpoint, session_factory=SequentialSession):
    out = Path(checkpoint)
    # An exclusive receipt prevents accidental repeats of a failed or completed run.
    with (out / 'execution-started.json').open('x') as output:
        json.dump(dict(controller=os.getpid(), wall_ns=time.time_ns()), output)
    session = session_factory(out)
    primary = None
    result = None
    try:
        session.start()
        rows = [session.request(role) for role in ['warmup-1', 'warmup-2', 'measured']]
        require(len({r['response']['content'] for r in rows}) == 1, 'H deterministic output mismatch')
        session.client.stop()
        result = dict(status='REQUESTS_COMPLETE_PENDING_CLEANUP', rows=rows,
                      scope='Controlled CPU sequential single-request functionality only',
                      historical_strict_acceptance='FAILED', historical_safety_verdict='FAIL',
                      integrated_safety_acceptance='NOT_EVALUATED', performance_claim='NOT_EVALUATED')
    except BaseException as error:
        primary = error
    finally:
        try:
            cleanup_errors = session.cleanup()
        except BaseException as error:
            cleanup_errors = [type(error).__name__ + ': ' + str(error)]
        try:
            save(out / 'cleanup.json', dict(status='FAIL' if cleanup_errors else 'PASS', errors=cleanup_errors))
        except BaseException as error:
            cleanup_errors.append('H cleanup evidence write failed: ' + repr(error))
    if primary is None and not cleanup_errors:
        try:
            deadline = time.monotonic() + 3
            while not (out / 'loader-exit.txt').exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            exit_status = (out / 'loader-exit.txt').read_text().split()
            require(exit_status == ['0', '0'], 'H loader/tee exit failed: ' + repr(exit_status))
            terminal = read(out / 'h-control-complete.json')['terminal']
            validate_terminal(read(out / 'scheduler-stats.json'), terminal)
            save(out / 'loaded-object-identity.json', session.verify_loader(terminal))
            result['status'] = 'H_CONTROLLED_SINGLE_REQUEST_PASS'
            save(out / 'summary.json', result)
        except BaseException as error:
            primary = error
    if primary is not None or cleanup_errors:
        save_preserving(out / 'failure.json', dict(primary=None if primary is None else type(primary).__name__ + ': ' + str(primary),
                                       cleanup=cleanup_errors, retry='EXPLICIT_NEW_CHECKPOINT_AFTER_IDENTITY_AND_CLEANUP_AUDIT'), primary)
        if primary is not None:
            raise primary
        raise RuntimeError('H cleanup failed: ' + repr(cleanup_errors))
    return result
