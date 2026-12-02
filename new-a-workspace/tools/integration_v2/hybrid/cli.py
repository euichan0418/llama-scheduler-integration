# SPDX-License-Identifier: GPL-2.0
"""Explicit H commands routed through the existing Integration V2 entrypoint."""
import argparse
import fcntl
import os
import signal
import subprocess
import sys
from pathlib import Path

from intel_experiment import clean_env, guard
import runtime
from . import build, session


def execute_owned(checkpoint, session_factory=None):
    def interrupted(number, _frame):
        raise InterruptedError('H controller signal ' + str(number))
    previous = {sig: signal.signal(sig, interrupted) for sig in [signal.SIGINT, signal.SIGTERM]}
    try:
        if session_factory is None:
            return session.execute(checkpoint)
        return session.execute(checkpoint, session_factory)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def main(argv):
    parser = argparse.ArgumentParser(description='H opt-in CPU sequential single-request integration; kernel validation pending')
    commands = parser.add_subparsers(dest='action', required=True)
    tests = commands.add_parser('h-test', help='Native/mock H tests without requiring H dependencies for ordinary CPU tests')
    tests.add_argument('--output', type=Path)
    compile_parser = commands.add_parser('h-build', help='Compile only; never install, attach or infer')
    compile_parser.add_argument('--build-dir', type=Path, required=True)
    compile_parser.add_argument('--output', type=Path, required=True)
    installer = commands.add_parser('h-install', help='Manual administrator installation; never loads BPF')
    installer.add_argument('--bundle', type=Path, required=True)
    stage = commands.add_parser('h-stage-controller-update', help='Seal controller-only receipt update without copying/building/installing native assets')
    stage.add_argument('--installation', type=Path, required=True)
    stage.add_argument('--receipt', type=Path, required=True)
    update = commands.add_parser('h-install-controller-update', help='Manual root receipt-only installation; preserves old manifest, never loads BPF')
    update.add_argument('--installation', type=Path, required=True)
    update.add_argument('--receipt', type=Path, required=True)
    checker = commands.add_parser('h-check', help='BPF ELF, D callback and open-only checks; never loads BPF')
    checker.add_argument('--bundle', type=Path, required=True)
    checker.add_argument('--output', type=Path, required=True)
    prepare_parser = commands.add_parser('h-prepare', help='Generate a manual loader checkpoint without sudo/load/inference')
    prepare_parser.add_argument('--installation', type=Path, required=True)
    prepare_parser.add_argument('--model', type=Path, required=True)
    prepare_parser.add_argument('--owner-pid', type=int, required=True)
    prepare_parser.add_argument('--output', type=Path, required=True)
    runtime.add_configuration(prepare_parser)
    prepare_parser.set_defaults(profile='unified-conservative', policy='phase-fixed', pool='roles', transport='scalar',
                                mixed_prefill='off', action='h-prepare', relaxed_host_checks=False)
    once = commands.add_parser('h-once', help='One normal-user terminal: preflight, scoped receipt update, foreground auth, Loader, requests, cleanup')
    once.add_argument('--configuration', type=Path, required=True)
    once.add_argument('--output', type=Path, required=True)
    once.add_argument('--check', action='store_true')
    run = commands.add_parser('h-run', help='Controlled sequential requests after a separately approved manual load')
    run.add_argument('--checkpoint', type=Path, required=True)
    preflight = commands.add_parser('h-preflight', help='Read-only disabled boundary check; never calls sudo')
    preflight.add_argument('--checkpoint', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.action == 'h-once':
        from .one_terminal import main as once_main
        argv = ['--configuration', str(args.configuration), '--output', str(args.output)]
        if args.check: argv.append('--check')
        raise SystemExit(once_main(argv))
    if args.action == 'h-install':
        print(build.install(args.bundle.resolve(strict=True)))
        return
    if args.action == 'h-install-controller-update':
        print(build.install_controller_update(args.installation.resolve(strict=True), args.receipt.resolve(strict=True)))
        return
    if args.action != 'h-run':
        guard()
    else:
        if os.getuid() == 0:
            parser.error('h-run must run as the normal user, never through sudo')
    runtime.STATE.mkdir(parents=True, exist_ok=True)
    with (runtime.WORKSPACE / 'state/.measurement.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == 'h-test':
            if args.output and args.output.exists():
                parser.error('h-test output already exists; preserve previous evidence')
            command = [sys.executable, '-B', str(build.HERE / 'tests/run.py')]
            if args.output:
                command.append(str(args.output.resolve()))
            subprocess.run(command, check=True, timeout=180, env=clean_env())
        elif args.action == 'h-build':
            print(build.build(args.output.resolve(), args.build_dir.resolve(strict=True)))
        elif args.action == 'h-check':
            from .static import check
            from intel_experiment import save
            if args.output.exists():
                parser.error('h-check output already exists; preserve previous evidence')
            result = check(args.bundle.resolve(strict=True))
            save(args.output, result)
            print(result['status'])
        elif args.action == 'h-stage-controller-update':
            print(build.stage_controller_update(args.installation.resolve(strict=True), args.receipt.resolve()))
        elif args.action == 'h-prepare':
            session.prepare(args)
        elif args.action == 'h-preflight':
            session.preflight(args.checkpoint.resolve(strict=True))
        else:
            result = execute_owned(args.checkpoint.resolve(strict=True))
            print(result['status'])
