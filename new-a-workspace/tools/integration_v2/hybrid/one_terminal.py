# SPDX-License-Identifier: GPL-2.0
#!/usr/bin/env python3
"""Normal-user lifecycle supervisor. Never run through sudo. No policy edits."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write('\n')


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Cancelled(RuntimeError):
    pass


class ControllerReceiptPending(RuntimeError):
    pass


class Product:
    """Adapter around the pinned official entrypoints, not a research launcher."""
    mock = False

    def __init__(self, config, require_terminal=True):
        self.require_terminal = require_terminal
        self.c = read(config)
        self.w = Path(self.c['worktree'])
        sys.path.insert(0, str(self.w/'new-a-workspace/tools/integration_v2'))
        import runtime
        from hybrid import build, session
        self.runtime, self.build, self.session = runtime, build, session
        self.manifest = None
        self.pending_update = False
        self.new_receipt = None

    def validate(self, out):
        require(os.getuid() != 0 and os.sched_getscheduler(0) == os.SCHED_OTHER,
                'Use a normal-user SCHED_OTHER terminal, never sudo the runner')
        if self.require_terminal:
            require(sys.stdin.isatty(), 'A normal interactive terminal is required for foreground sudo')
            with open('/dev/tty', 'rb', buffering=0) as terminal:
                require(os.isatty(terminal.fileno()), 'A controlling terminal is required')
        self.session.safe_boundary()
        for command, expected in [(['rev-parse', 'HEAD'], self.c['head']),
                                  (['branch', '--show-current'], self.c['branch']),
                                  (['status', '--porcelain', '--untracked-files=no'], '')]:
            actual = subprocess.check_output(['git', '-C', str(self.w), *command], text=True).strip()
            require(actual == expected, 'Pinned worktree/commit/clean check failed: '+str(command))
        self.manifest = read(Path(self.c['bundle'])/'h-manifest.json')
        self.build.verify_artifacts(Path(self.c['bundle']), self.manifest)
        self.build.server_contract(Path(self.c['engine']))
        root = Path(self.c['installation'])
        require(root.exists(), 'Verified installation required; this runner never installs or overwrites assets')
        require(sha(root/'h-manifest.json') == self.c['manifest_sha256'] == sha(Path(self.c['bundle'])/'h-manifest.json'),
                'Installed/bundle manifest identity differs')
        self.build.verify_artifacts(root, self.manifest)
        current = self.build.source_identity()
        self.pending_update = current != self.manifest['sources']
        if self.pending_update:
            self.new_receipt = out/'controller-receipt.json'
            self.build.stage_controller_update(root, self.new_receipt)
        else:
            self.build.verify_bundle(root)
        for path in [root, *root.parents, root/'h-manifest.json', *[root/n for n in self.manifest['files']]]:
            st = path.lstat()
            require(not path.is_symlink() and st.st_uid == 0 and not st.st_mode & 0o022,
                    'Untrusted root asset: '+str(path))
        from intel_experiment import sha as large_sha, MODEL_SHA
        require(large_sha(Path(self.c['model'])) == MODEL_SHA, 'Frozen model differs')
        effective = self.resource_configuration()
        self.session.validate_mode(dict(effective, parallel=1))
        tiers = [[c for c in tier if c in effective['cpus']] for tier in effective['topology']['portable_plan']['policy']['tiers']]
        require((effective['threads'], effective['batch_threads'], effective['threads_http']) == (4, 8, 8)
                and list(map(len, tiers)) == [4, 4, 0], 'Approved 4/8 P4+E4 resources differ')
        observed = self.session.host(effective['cpus'])
        require(observed['settings'] == self.c['settings'], 'Approved power/AC baseline changed')
        save(out/'preparation-host.json', dict(effective=effective, host=observed))
        save(out/'identity.json', dict(commit=self.c['head'], branch=self.c['branch'],
             worktree=str(self.w), manifest_sha256=self.c['manifest_sha256'],
             engine=self.manifest['engine'], files=self.manifest['files'],
             model_sha256=MODEL_SHA, runner_sha256=sha(__file__), kernel=os.uname().release,
             previous=self.c['previous'], mock=False))

    def resource_configuration(self):
        options = argparse.ArgumentParser()
        self.runtime.add_configuration(options)
        options.set_defaults(relaxed_host_checks=False, action='h-prepare')
        selected = options.parse_args(['--resources', 'intel-hybrid-auto', '--profile', 'unified-conservative',
                                      '--policy', 'phase-fixed', '--pool', 'roles', '--transport', 'scalar'])
        return self.runtime.resolve(selected, self.manifest['engine'])

    def needs_update(self):
        return self.pending_update

    def update_command(self, out):
        return ['sudo', '-n', '/usr/bin/env', '-i', 'PATH=/usr/bin:/bin', '/usr/bin/python3', '-B',
                str(self.w/'new-a-workspace/tools/integration_v2/runtime.py'), 'h-install-controller-update',
                '--installation', self.c['installation'], '--receipt', str(self.new_receipt)]

    def check_updated(self, out):
        self.manifest = self.build.verify_bundle(Path(self.c['installation']))
        require(sha(Path(self.c['installation'])/'h-manifest.json') == sha(self.new_receipt), 'Installed controller receipt differs')
        save(out/'controller-update-complete.json', dict(status='UPDATED', manifest_sha256=sha(self.new_receipt)))

    def prepare_command(self, out, owner):
        return ['bash', str(self.w/'new-a-workspace/scripts/integration_v2.sh'), 'h-prepare',
                '--installation', self.c['installation'], '--model', self.c['model'],
                '--resources', 'intel-hybrid-auto', '--profile', 'unified-conservative',
                '--policy', 'phase-fixed', '--pool', 'roles', '--transport', 'scalar',
                '--mixed-prefill', 'off', '--owner-pid', str(owner), '--output', str(out/'checkpoint')]

    def check_prepared(self, out):
        cp = read(out/'checkpoint/checkpoint.json')
        e = cp['effective']
        self.session.validate_mode(e)
        tiers = [[c for c in tier if c in e['cpus']] for tier in e['topology']['portable_plan']['policy']['tiers']]
        require((e['threads'], e['batch_threads'], e['threads_http'], cp['parallel']) == (4, 8, 8, 1)
                and list(map(len, tiers)) == [4, 4, 0], 'Approval requires actual 4/8, HTTP8, parallel1, P4+E4')
        require(cp['owner_pid'] == os.getpid() and cp['owner_start'] == self.session.scx.proc_start(os.getpid()),
                'Owner must be this live normal-user supervisor, not another terminal PID')
        require(cp['host']['settings'] == self.c['settings'], 'Power configuration differs from approved baseline')
        # h-preflight is still run before and after authentication, immediately before load.

    def preflight_command(self, out):
        return ['bash', str(self.w/'new-a-workspace/scripts/integration_v2.sh'),
                'h-preflight', '--checkpoint', str(out/'checkpoint')]

    def authentication_command(self, out):
        return ['sudo', '-v']

    def loader_command(self, out):
        cp = read(out/'checkpoint/checkpoint.json')
        root, check = Path(cp['installation']), out/'checkpoint'
        original = ['sudo', '/usr/bin/env', '-i', 'PATH=/usr/bin:/bin', '/usr/bin/timeout',
                    '--signal=TERM', '--kill-after=20s', '480s', str(root/'loader'),
                    '--topology', str(check/'topology.bin'), '--diagnostics-output', str(check/'scheduler-stats.json'),
                    '--phase-uid', str(cp['uid']), '--phase-register-socket', cp['socket'],
                    '--server-exe', str(root/'engine/bin/llama-server'),
                    '--marker-elf', str(root/'engine/bin/libllama-server-impl.so'),
                    '--guard-domain', str(check/'guard-domain.bin'), '-v']
        expected = shlex.join(original)+' 2>&1 | tee '+shlex.quote(str(check/'loader.log'))
        require(expected in (check/'load.sh').read_text().splitlines(),
                'Generated official loader command differs; do not approximate or eval it')
        # Both sudo children have this same parent and controlling TTY; no setsid/PTY hop.
        # No password or stdin forwarding. Expiry here is a recorded failure, never a retry.
        return ['sudo', '-n', *original[1:]]

    def state(self, out):
        return self.session.scx.SCHED_EXT.read_text().strip()

    def ready(self, out):
        log = (out/'checkpoint/loader.log').read_text(errors='replace')
        matches = re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$', log, re.M)
        if not ('FULL_GUARD_MONITOR_READY\n' in log and 'waiting for selected child\n' in log
                and self.state(out) == 'enabled'):
            return False
        require(len(matches) == 1, 'Loaded object identity missing or duplicated')
        identity = json.loads(matches[0])
        require(identity['policy'] == 'H' and identity['object_sha256'] == self.manifest['files']['h.bpf.o']
                and len(identity['programs']) == 12, 'Ready object differs from approved bundle')
        save(out/'loader-ready.json', dict(status='READY', identity=identity,
             owner_pid=os.getpid(), observed_monotonic_ns=time.monotonic_ns(), mock=self.mock))
        return True

    def controller_command(self, out):
        return ['bash', str(self.w/'new-a-workspace/run.sh'), '--h-prefill-gate',
                '--checkpoint', str(out/'checkpoint')]

    def observe_owned(self, out, controller_pid):
        proof = out/'owned-launcher.json'
        source = out/'checkpoint/processes.json'
        if proof.exists() or not source.exists():
            return
        try:
            server = read(source)['server']
            if self.session.scx.proc_start(server['pid']) != int(server['starttime']):
                return
            text = Path(f"/proc/{server['pid']}/status").read_text()
            parent = int(re.search(r'^PPid:\s+(\d+)$', text, re.M)[1])
            parent_text = Path(f'/proc/{parent}/status').read_text()
            require(int(re.search(r'^PPid:\s+(\d+)$', parent_text, re.M)[1]) == controller_pid,
                    'Launcher is not a child of our official controller')
            executable = Path(self.c['installation'])/'llama_scx_child'
            require(Path(f'/proc/{parent}/exe').resolve() == executable and
                    Path(f'/proc/{parent}').stat().st_uid == os.getuid() and os.getpgid(parent) == parent,
                    'Launcher identity/group differs; never kill an unrelated process')
            save(proof, dict(pid=parent, starttime=self.session.scx.proc_start(parent), exe=str(executable)))
        except (FileNotFoundError, ProcessLookupError, json.JSONDecodeError):
            pass

    def orphan_cleanup(self, out):
        """Only pinned selected-server/launcher identities, via pidfd; no name-wide kill."""
        sources = []
        if (out/'checkpoint/processes.json').exists():
            sources.append(read(out/'checkpoint/processes.json')['server'])
        if (out/'owned-launcher.json').exists():
            sources.append(read(out/'owned-launcher.json'))
        forced = []
        import select
        for saved in sources:
            pid = saved['pid']
            try:
                fd = os.pidfd_open(pid)
            except ProcessLookupError:
                continue
            try:
                try:
                    same = (self.session.scx.proc_start(pid) == int(saved['starttime']) and
                            Path(f'/proc/{pid}/exe').resolve() == Path(saved['exe']))
                except FileNotFoundError:
                    continue
                if not same:
                    continue  # PID reuse: never signal the new process.
                require(Path(f'/proc/{pid}').stat().st_uid == os.getuid(), 'Orphan UID differs; no signal sent')
                poll = select.poll(); poll.register(fd, select.POLLIN)
                if poll.poll(100):
                    continue
                signal.pidfd_send_signal(fd, signal.SIGTERM)
                if not poll.poll(10000):
                    signal.pidfd_send_signal(fd, signal.SIGKILL)
                    require(poll.poll(5000), 'Pinned process still alive after bounded cleanup')
                forced.append('Forced pinned process cleanup required: '+str(pid)+'; not a successful sample')
            finally:
                os.close(fd)
        return forced

    def cleanup_audit(self, out, controller_started, loader_started):
        self.session.safe_boundary()
        if controller_started:
            require(read(out/'checkpoint/cleanup.json')['status'] == 'PASS', 'Official controller cleanup is missing/failed')
        if loader_started:
            stats = read(out/'checkpoint/scheduler-stats.json')
            require(stats['hybrid_links_errors'] == 0 and stats['hybrid_links_attached'] == stats['hybrid_links_closed'],
                    'Loader-owned call link cleanup is unverified/failed')
        return dict(sched_ext='disabled', global_bpf_link_inventory='NOT_VERIFIED',
                    fd_scope='Owned processes reaped; kernel closes their FDs; no global FD inventory', mock=False)

    def result_audit(self, out):
        cp = out/'checkpoint'
        summary = read(cp/'summary.json')
        require(summary['status'] == 'H_CONTROLLED_SINGLE_REQUEST_PASS', 'Official H validation did not pass')
        terminal = read(cp/'h-control-complete.json')['terminal']
        self.session.validate_terminal(read(cp/'scheduler-stats.json'), terminal)
        rows = []
        for role in ['warmup-1', 'warmup-2', 'measured']:
            r = read(cp/(role+'-response.json'))
            require(r['timings']['cache_n'] == 0 and r['timings']['prompt_n'] == 920
                    and r['tokens_predicted'] == 128, 'Output token/cache contract differs')
            rows.append(dict(role=role, timings=r['timings'], content_sha256=hashlib.sha256(r['content'].encode()).hexdigest()))
        require(len({r['content_sha256'] for r in rows}) == 1, 'Deterministic output differs')
        return dict(status='H_CONTROLLED_SINGLE_REQUEST_PASS', rows=rows,
                    request_process_cpu_time='NOT_AVAILABLE_IN_43fa7e4', performance_claim='NOT_EVALUATED')


class Supervisor:
    def __init__(self, backend, out, ready_timeout=120, request_timeout=450,
                 request_grace=45, root_limit=505):
        self.b, self.out = backend, Path(out)
        self.ready_timeout, self.request_timeout = ready_timeout, request_timeout
        self.request_grace, self.root_limit = request_grace, root_limit
        self.children, self.codes, self.logs = {}, {}, []
        self.primary, self.errors = None, []
        self.cancel_signal = None
        self.root_started = None
        self.stage = 'INITIAL'
        self.receipt_written = False

    def record(self, event, **fields):
        with (self.out/'events.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(event=event, monotonic_ns=time.monotonic_ns(), **fields))+'\n')

    def interrupted(self, number, _frame):
        if self.cancel_signal is None:
            self.cancel_signal = number

    def check_cancel(self):
        if self.cancel_signal:
            raise Cancelled('Operator signal '+str(self.cancel_signal))

    def fail(self, stage, error):
        item = dict(stage=stage, type=type(error).__name__, message=str(error))
        if self.primary is None:
            self.primary = item
        else:
            self.errors.append(item)

    def spawn(self, name, command, *, log=True, group=False, stdin=None):
        require(name not in self.children, 'No process retry permitted: '+name)
        output = None
        if log:
            output = (self.out/(name+'.log')).open('x')
            self.logs.append(output)
        process = subprocess.Popen(command, cwd=self.b.w, stdin=stdin, stdout=output,
                                   stderr=subprocess.STDOUT if log else None,
                                   start_new_session=group, close_fds=True)
        self.children[name] = process
        self.record('START', name=name, pid=process.pid, argv=command, separate_session=group)
        return process

    def collect(self):
        for name, child in self.children.items():
            code = child.poll()
            if code is not None and name not in self.codes:
                self.codes[name] = code
                self.record('EXIT', name=name, pid=child.pid, code=code)
        if all(n in self.codes for n in ['loader', 'tee']) and not self.receipt_written:
            with (self.out/'checkpoint/loader-exit.txt').open('x') as stream:
                stream.write(f"{self.codes['loader']} {self.codes['tee']}\n")
            self.receipt_written = True

    def wait_tool(self, name, command, timeout=120, log=True):
        self.stage = name
        child = self.spawn(name, command, log=log)
        deadline = None if timeout is None else time.monotonic()+timeout
        while child.poll() is None:
            self.check_cancel()
            require(deadline is None or time.monotonic()<deadline, name+' timed out')
            time.sleep(0.025)
        self.collect()
        require(child.returncode == 0, name+' exited '+str(child.returncode)+'; see stage log/terminal')

    def start_loader(self):
        self.stage = 'START_LOADER'
        command = self.b.loader_command(self.out)
        # Preserve a real two-process pipeline and its actual statuses, as load.sh does.
        with (self.out/'checkpoint/loader.log').open('x'):
            pass
        root = subprocess.Popen(command, cwd=self.b.w, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, close_fds=True)
        self.children['loader'] = root
        self.root_started = time.monotonic()
        self.record('START', name='loader', pid=root.pid, argv=command, separate_session=False)
        try:
            tee = subprocess.Popen(['tee', '--ignore-interrupts', '-a', str(self.out/'checkpoint/loader.log')], stdin=root.stdout,
                                   close_fds=True)
            self.children['tee'] = tee
            self.record('START', name='tee', pid=tee.pid, argv=['tee', '--ignore-interrupts', '-a', str(self.out/'checkpoint/loader.log')])
        finally:
            root.stdout.close()
        # No filtering: complete verifier/exit output goes to terminal AND loader.log.
        # tee ignores terminal SIGINT so final Loader cleanup output can still drain.

    def signal_child(self, name, number, group=False):
        child = self.children.get(name)
        if child is None or child.poll() is not None:
            return
        try:
            if group:
                os.killpg(child.pid, number)
            else:
                child.send_signal(number)
            self.record('SIGNAL', name=name, signal=number, group=group)
        except ProcessLookupError:
            pass
        except OSError as error:
            self.errors.append(dict(stage='SIGNAL_'+name, message=str(error)))
            # Never reauthenticate while attached. Keep owner alive for timeout/Guard.

    def finish_children(self):
        self.stage = 'CLEANUP'
        controller = self.children.get('controller')
        if controller and controller.poll() is None:
            self.signal_child('controller', signal.SIGINT, group=True)
            deadline = time.monotonic()+self.request_grace
            while controller.poll() is None and time.monotonic()<deadline:
                self.collect(); time.sleep(0.025)
            if controller.poll() is None:
                self.errors.append(dict(stage='CLEANUP', message='Controller exceeded graceful cleanup budget'))
                self.signal_child('controller', signal.SIGKILL, group=True)
                controller.wait(timeout=5)
        try:
            self.errors.extend(dict(stage='ORPHAN_CLEANUP', message=m) for m in self.b.orphan_cleanup(self.out))
        except BaseException as error:
            self.errors.append(dict(stage='ORPHAN_CLEANUP', message=repr(error)))
        # Stop a root Loader waiting without a child, or left after failed request cleanup.
        root = self.children.get('loader')
        if root and root.poll() is None:
            print('CLEANUP_WAIT_ROOT: keeping owner alive; no reauthentication while attached; existing 480s/20s root timeout remains in force.', flush=True)
            self.signal_child('loader', signal.SIGINT)
            deadline = max(time.monotonic()+3, self.root_started+self.root_limit)
            while root.poll() is None and time.monotonic()<deadline:
                self.collect(); time.sleep(0.025)
            if root.poll() is None:
                self.errors.append(dict(stage='ROOT_CLEANUP', message='Privileged timeout/Guard exit unverified; STOP, no retry'))
        tee = self.children.get('tee')
        if tee and tee.poll() is None and (root is None or root.poll() is not None):
            try:
                tee.wait(timeout=3)  # Drain final verifier/exit records before any termination.
            except subprocess.TimeoutExpired:
                self.errors.append(dict(stage='TEE_CLEANUP', message='Log pump did not reach EOF'))
        # Remaining normal-user stage children and log pump are owned Popen objects.
        for name, child in self.children.items():
            if name in ['controller', 'loader'] or child.poll() is not None:
                continue
            self.signal_child(name, signal.SIGTERM)
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.errors.append(dict(stage='CHILD_CLEANUP', message=name+' did not terminate'))
                self.signal_child(name, signal.SIGKILL)
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        self.collect()
        for child in self.children.values():
            if child.poll() is None:
                self.errors.append(dict(stage='CHILD_CLEANUP', message='Child not reaped: '+str(child.pid)))
        for stream in self.logs:
            stream.close()

    def run(self, check_only=False):
        self.out.mkdir(mode=0o700, parents=True, exist_ok=False)
        previous = {s: signal.signal(s, self.interrupted) for s in [signal.SIGINT, signal.SIGTERM]}
        status, result, cleanup = 'FAILED', None, None
        try:
            save(self.out/'started.json', dict(owner_pid=os.getpid(), uid=os.getuid(),
                 scope='NONPRIVILEGED_CHECK_ONLY' if check_only else 'ONE_CONTROLLED_H_FUNCTIONAL_ATTEMPT', mock=self.b.mock))
            self.stage = 'PREPARATION'
            self.b.validate(self.out)
            self.check_cancel()
            if self.b.needs_update():
                if check_only:
                    raise ControllerReceiptPending('CONTROLLER_RECEIPT_UPDATE_PENDING; staged and verified without sudo; official preflight runs after update')
                print('CONTROLLER_RECEIPT_UPDATE: reuse native assets, preserve previous receipt; foreground sudo authentication.', flush=True)
                self.wait_tool('authentication', self.b.authentication_command(self.out), timeout=None, log=False)
                self.wait_tool('controller-receipt-update', self.b.update_command(self.out))
                self.b.check_updated(self.out)
            self.wait_tool('prepare', self.b.prepare_command(self.out, os.getpid()))
            self.b.check_prepared(self.out)
            self.wait_tool('preflight-before-auth', self.b.preflight_command(self.out))
            if check_only:
                status = 'ONE_TERMINAL_PREPARATION_PASS_NO_LOAD'
            else:
                print('SUDO_AUTH: foreground sudo -v; no password is read or logged by this runner.', flush=True)
                if 'authentication' not in self.children:
                    self.wait_tool('authentication', self.b.authentication_command(self.out), timeout=None, log=False)
                self.wait_tool('preflight-after-auth', self.b.preflight_command(self.out))
                self.start_loader()
                self.stage = 'WAIT_READY'
                deadline = time.monotonic()+self.ready_timeout
                while True:
                    self.check_cancel(); self.collect()
                    require('loader' not in self.codes, 'Loader exited before readiness: '+str(self.codes.get('loader')))
                    require('tee' not in self.codes, 'Loader log pump exited before readiness')
                    if self.b.ready(self.out):
                        break
                    require(time.monotonic()<deadline, 'Loader readiness timeout; server was not started')
                    time.sleep(0.025)
                print('LOADER_READY: verified signal/object/enabled; starting official controlled requests automatically.', flush=True)
                self.stage = 'REQUESTS'
                self.spawn('controller', self.b.controller_command(self.out), group=True)
                deadline = time.monotonic()+self.request_timeout
                root_exit_deadline = None
                while self.children['controller'].poll() is None:
                    self.check_cancel(); self.collect()
                    self.b.observe_owned(self.out, self.children['controller'].pid)
                    if 'loader' in self.codes and root_exit_deadline is None:
                        root_exit_deadline = time.monotonic()+self.request_grace
                        self.record('DRAIN_CONTROLLER_AFTER_LOADER_EXIT', code=self.codes['loader'])
                    require(root_exit_deadline is None or time.monotonic()<root_exit_deadline,
                            'Controller did not finish its own cleanup after Loader exit')
                    require(time.monotonic()<deadline, 'Controller time limit expired')
                    time.sleep(0.025)
                self.collect()
                if self.codes['controller'] != 0 and (self.out/'checkpoint/failure.json').exists():
                    failure = read(self.out/'checkpoint/failure.json')
                    if failure.get('primary'):
                        self.fail('PRODUCT_REQUEST', RuntimeError(failure['primary']))
                if self.codes.get('loader', 0) != 0:
                    self.errors.append(dict(stage='LOADER_EXIT', message='Actual Loader proxy exit '+str(self.codes['loader'])))
                require(self.codes['controller'] == 0, 'Official request controller exited '+str(self.codes['controller']))
                self.stage = 'WAIT_LOADER_EXIT'
                deadline = time.monotonic()+20
                while any(self.children[n].poll() is None for n in ['loader', 'tee']):
                    self.check_cancel(); self.collect()
                    require(time.monotonic()<deadline, 'Loader did not finish after controller STOP/cleanup')
                    time.sleep(0.025)
                self.collect()
                require(self.codes['loader'] == self.codes['tee'] == 0, 'Loader/tee exit was not 0/0')
                self.stage = 'RAW_AUDIT'
                result = self.b.result_audit(self.out)
                status = 'H_ONE_TERMINAL_FUNCTIONAL_PASS'
        except ControllerReceiptPending as notice:
            status = 'ONE_TERMINAL_CONTROLLER_UPDATE_REQUIRED_NO_LOAD'
            self.record('CONTROLLER_RECEIPT_UPDATE_PENDING', message=str(notice))
        except BaseException as error:
            self.fail(self.stage, error)
        finally:
            try:
                self.finish_children()
            except BaseException as error:
                self.errors.append(dict(stage='SUPERVISOR_CLEANUP', message=repr(error)))
            try:
                cleanup = self.b.cleanup_audit(self.out, 'controller' in self.children, 'loader' in self.children)
            except BaseException as error:
                self.errors.append(dict(stage='CLEANUP_AUDIT', message=repr(error)))
            if self.cancel_signal and self.primary is None:
                self.fail('OPERATOR_CANCEL', Cancelled('Operator signal '+str(self.cancel_signal)))
            if self.primary or self.errors:
                status = 'H_ONE_TERMINAL_FAILED'
            product_failure = None
            if (self.out/'checkpoint/failure.json').exists():
                try:
                    product_failure = read(self.out/'checkpoint/failure.json')
                except BaseException as error:
                    self.errors.append(dict(stage='READ_PRODUCT_FAILURE', message=repr(error)))
                    status = 'H_ONE_TERMINAL_FAILED'
            report = dict(status=status, primary_error=self.primary, cleanup_errors=self.errors,
                          product_failure=product_failure,
                          exit_code_scope='Actual return codes of directly managed stage/loader-proxy/tee/controller processes',
                          server_launcher_exit_codes='NOT_AVAILABLE_IN_UNCHANGED_43fa7e4_CONTROLLER',
                          exit_codes=self.codes, owned_pids={n:c.pid for n,c in self.children.items()},
                          cleanup=cleanup, result=result, mock=self.b.mock,
                          retry='NO_AUTOMATIC_RETRY_PRESERVE_THIS_ATTEMPT', signal=self.cancel_signal)
            try:
                save(self.out/'supervisor-result.json', report)
            finally:
                for number, handler in previous.items():
                    signal.signal(number, handler)
            print(('MOCK_ONLY ' if self.b.mock else '')+status+' evidence='+str(self.out), flush=True)
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--check', action='store_true', help='Nonprivileged checks only; does not install pending receipts')
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error('Attempt exists; preserve evidence and do not retry: '+str(args.output))
    backend = Product(args.configuration.resolve(strict=True), require_terminal=not args.check)
    result = Supervisor(backend, args.output.resolve()).run(check_only=args.check)
    if result['status'] == 'ONE_TERMINAL_CONTROLLER_UPDATE_REQUIRED_NO_LOAD':
        return 2
    return 0 if result['status'] in ['ONE_TERMINAL_PREPARATION_PASS_NO_LOAD', 'H_ONE_TERMINAL_FUNCTIONAL_PASS'] else 1
