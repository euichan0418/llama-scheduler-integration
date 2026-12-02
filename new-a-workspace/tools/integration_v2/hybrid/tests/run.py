# SPDX-License-Identifier: GPL-2.0
"""Unprivileged native-process tests. No real loader, sudo or inference allowed."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
CODE = HERE.parent / 'scheduler'
WS = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(WS / 'tools'), str(HERE / 'tests')]
from native_policy import compile_and_check


def main():
    assert os.getuid() != 0
    processes = []
    def audit(event, args):
        if event == 'open':
            path, _, flags = args
            if isinstance(path, (str, bytes)) and os.fsdecode(path).startswith(('/sys/', '/proc/')) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                raise RuntimeError('FORBIDDEN_SYSFS_OR_PROC_WRITE')
        if event != 'subprocess.Popen':
            return
        executable, argv = args[:2]
        name = Path(str(executable)).name
        if name in {'sudo', 'llama-server', 'loader', 'bpftool'}:
            raise RuntimeError('FORBIDDEN_PRIVILEGED_OR_INFERENCE_PROCESS ' + name)
        if name == 'loader-mock' and (len(argv) < 2 or argv[1] != '--mock'):
            raise RuntimeError('Native loader mock entrypoint required')
        processes.append(name)
    sys.addaudithook(audit)
    with tempfile.TemporaryDirectory(prefix='integration-h-tests-') as temporary:
        output = Path(temporary)
        os.environ['NEWA_H_TEST_BUILD'] = str(output)
        include = WS / 'scheduler/include'
        (output / 'engine-seal.h').write_text('#define H_SERVER_ELF "/nonexistent"\n#define H_MARKER_ELF "/nonexistent"\nstatic const struct {const char *path,*sha256;} h_engine_assets[]={{"/nonexistent",""}};\n')
        deps = WS / 'src/llama/examples/gguf-hash/deps/sha256'
        def compile(args):
            subprocess.run(['cc', '-O2', '-g', '-Wall', '-Wextra', '-Werror', *args], check=True)
        compile(['-shared', '-fPIC', '-pthread', '-I' + str(HERE/'native'), str(HERE/'tests/state_api.c'), '-o', str(output/'state-api.so')])
        compile([str(HERE/'tests/mock_target.c'), '-o', str(output/'mock-target')])
        compile(['-shared', '-fPIC', *['-I'+str(p) for p in [HERE/'native', output, deps, deps.parent]],
                 str(HERE/'tests/root_asset_api.c'), str(deps/'sha256.c'), '-o', str(output/'root-assets.so')])
        compile(['-Wno-misleading-indentation', '-std=gnu11', '-DH_MOCK', '-DNEW_A_DIAGNOSTICS',
                 '-DRUNTIME_OBJECT_SHA256="MOCK_NO_BPF"', '-DRUNTIME_POLICY="MOCK"', '-DH_DECODE_ELF="/nonexistent"',
                 *['-I'+str(p) for p in [HERE/'native', include, CODE, output, deps, deps.parent]],
                 str(HERE/'native/loader.c'), str(deps/'sha256.c'), '-o', str(output/'loader-mock'), '-lbpf', '-lelf', '-lz'])
        compile(['-shared', '-fPIC', '-Wno-unused-function', '-I'+str(HERE/'native'),
                 str(HERE/'tests/callback_kernel_double.c'), '-o', str(output/'callback-double.so')])
        compile(['-Wno-unused-function', '-Wno-misleading-indentation', '-std=gnu11',
                 *['-I'+str(p) for p in [HERE/'native', include, CODE]],
                 '-DH_DECODE_ELF='+json.dumps(str(output/'callback-double.so')),
                 str(HERE/'tests/lifecycle_kernel_double.c'), '-o', str(output/'lifecycle-double'), '-lbpf'])
        compile(['-I'+str(include), '-I'+str(CODE), str(HERE/'tests/child_authority_double.c'), '-o', str(output/'child-authority-double')])
        compile([str(HERE/'tests/startup_server.c'), '-L'+str(output), '-l:callback-double.so',
                 '-Wl,-rpath,'+str(output), '-o', str(output/'startup-server')])
        scenarios = compile_and_check(HERE, output, include)
        if len(sys.argv)>1:
            os.environ['H_ONE_TEST_EVIDENCE'] = str(Path(sys.argv[1]).with_suffix(''))+'-supervisor'
            os.environ['NEWA_H_CONNECTION_EVIDENCE'] = str(Path(sys.argv[1]).with_suffix(''))+'-connection'
        suite = unittest.defaultTestLoader.discover(str(HERE/'tests'), pattern='test_*.py')
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        report = dict(status='PASS' if result.wasSuccessful() else 'FAIL', tests=result.testsRun,
                      selector_scenarios=scenarios, process_names=sorted(set(processes)),
                      actual_native_state_and_socket_protocol=True, kernel_verifier='NOT_RUN',
                      actual_attach='NOT_RUN', inference='NOT_RUN', sudo='NOT_RUN')
        destination = Path(sys.argv[1]) if len(sys.argv)>1 else None
        if destination:
            with destination.open('x') as stream:
                json.dump(report, stream, indent=2)
                stream.write('\n')
        print(json.dumps(report, indent=2))
        raise SystemExit(not result.wasSuccessful())


if __name__ == '__main__':
    main()
