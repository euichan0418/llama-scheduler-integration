"""Actual normal-user processes/sockets only; NO sudo/BPF/model/sysfs writes."""
import json, os
from pathlib import Path
import select, signal, socket, subprocess, sys, time

role, scenario, folder, owner = sys.argv[1:]
p = Path(folder); cp = p/'checkpoint'; owner = int(owner)

def write(name, value):
    with (p/name).open('x') as stream:json.dump(value,stream)

def response_socket(value):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
        client.settimeout(1);client.connect(str(cp/'mock.sock'));client.sendall(value.encode())
        assert client.recv(128)==b'ACK'

if role == 'prepare':
    if scenario == 'prepare-failure':raise SystemExit(11)
    cp.mkdir()
    write('checkpoint/checkpoint.json',dict(owner_pid=owner,scope='MOCK_NO_BPF'))
    (p/'mock-state').write_text('disabled')
    raise SystemExit(0)
if role == 'preflight':
    assert Path(f'/proc/{owner}').exists()
    if scenario == 'preflight-failure' or (scenario=='postauth-failure' and (p/'auth-scope.json').exists()):raise SystemExit(12)
    raise SystemExit(0)
if role == 'auth':
    if scenario == 'auth-failure':raise SystemExit(13)
    fields=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()
    write('auth-scope.json',dict(parent=os.getppid(),session=os.getsid(0),tty_nr=fields[4],stdin_isatty=os.isatty(0)))
    raise SystemExit(0)
if role == 'root':
    halt=False
    def stop(number,frame):
        global halt
        halt=True
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    try:
        scope=json.loads((p/'auth-scope.json').read_text())
        fields=Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()
        assert scope==dict(parent=os.getppid(),session=os.getsid(0),tty_nr=fields[4],stdin_isatty=os.isatty(0))
        write('root-scope.json',scope)
        if scenario=='loader-failure':raise SystemExit(17)
        if scenario=='auth-expired-at-load':raise SystemExit(18)
        if scenario=='missing-ready':
            while not halt:time.sleep(.01)
        else:
            if scenario=='delayed-ready':
                while not (p/'release-ready').exists() and not halt:time.sleep(.01)
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
                listener.bind(str(cp/'mock.sock'));listener.listen();listener.setblocking(False)
                (p/'mock-state').write_text('enabled')
                programs=[dict(id=i+1,symbol='mock'+str(i)) for i in range(12)]
                print('TOPOLOGY_DIRECT_OBJECT_IDENTITY: '+json.dumps(dict(policy='H',object_sha256=('e' if scenario=='wrong-identity' else 'f')*64,programs=programs)),flush=True)
                if scenario!='missing-guard':print('FULL_GUARD_MONITOR_READY',flush=True)
                print('llama_scx: partial weighted-vtime scheduler active; waiting for selected child',flush=True)
                while not halt:
                    if not select.select([listener],[],[],.01)[0]:continue
                    with listener.accept()[0] as client:
                        message=client.recv(128).decode();client.sendall(b'ACK')
                        write('mock-stop.json',dict(message=message,owner_alive=Path(f'/proc/{owner}').exists()))
                        halt=True
    finally:
        if (cp/'mock.sock').exists():(cp/'mock.sock').unlink()
        (p/'mock-state').write_text('disabled')
        write('checkpoint/scheduler-stats.json',dict(hybrid_links_attached=2,hybrid_links_closed=2,
              hybrid_links_errors=int(scenario=='cleanup-failure'),mock=True))
    raise SystemExit(19 if scenario=='drain-after-root-failure' else 0)
if role=='controller':
    assert (p/'mock-state').read_text()=='enabled'
    assert Path(f'/proc/{owner}').exists()
    write('controller-started.json',dict(owner=owner,owner_alive=True))
    child=subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(120)'],stderr=subprocess.DEVNULL)
    write('mock-child.json',dict(pid=child.pid))
    cancelled=False
    def cancel(number,frame):
        global cancelled
        cancelled=True
    signal.signal(signal.SIGINT,cancel);signal.signal(signal.SIGTERM,cancel)
    try:
        if scenario in ['request-timeout','ctrl-c','sigterm']:
            while not cancelled:time.sleep(.01)
        elif scenario in ['request-failure','cleanup-failure','drain-after-root-failure']:
            write('checkpoint/failure.json',dict(primary='PRIMARY_REQUEST_FAILURE',cleanup=[]))
        else:
            for index,role_name in enumerate(['warmup-1','warmup-2','measured'],1):
                write('checkpoint/'+role_name+'-response.json',dict(tokens_predicted=128,content='MOCK',
                      timings=dict(cache_n=1 if scenario=='cache-failure' else 0,prompt_n=920)))
                write('mock-generation-'+str(index)+'.json',dict(generation=index,role=role_name))
            write('checkpoint/summary.json',dict(status='MOCK_REQUESTS_PASS_NO_INFERENCE'))
    finally:
        if child.poll() is None:child.terminate()
        child.wait(timeout=3)
        write('mock-child-exit.json',dict(pid=child.pid,code=child.returncode))
        response_socket('CANCEL' if cancelled else 'STOP')
        write('checkpoint/cleanup.json',dict(status='PASS',mock=True))
    if cancelled:raise SystemExit(130)
    if scenario=='drain-after-root-failure':
        write('cleanup-in-progress.json',dict(scope='MOCK_PRODUCT_CLEANUP'))
        deadline=time.monotonic()+4
        while not (p/'release-cleanup').exists() and time.monotonic()<deadline:time.sleep(.01)
    if scenario in ['request-failure','cleanup-failure','drain-after-root-failure']:raise SystemExit(23)
    deadline=time.monotonic()+3
    while not (cp/'loader-exit.txt').exists() and time.monotonic()<deadline:time.sleep(.01)
    assert (cp/'loader-exit.txt').read_text().split()==['0','0']
    raise SystemExit(0)
