# SPDX-License-Identifier: GPL-2.0
"""One common integrated server/client clock. Only H has real ARM/DISARM."""
import hashlib,json,os,re,secrets,select,shutil,signal,socket,subprocess,threading,time
from pathlib import Path
from intel_experiment import require,read,save,sha
import runtime,scx
from hybrid import session as h
from hybrid.client import Client,run_request,save_preserving
from . import assets

class NoPolicyControl:
    """C/D require no per-request policy channel; emits no synthetic ACK or ARM."""
    def stop(self):pass
    def close(self):pass

def workers(pid,e):
    rows=[];policy=0 if e['scheduler']=='SCHED_OTHER'else 7
    for p in Path(f'/proc/{pid}/task').glob('[0-9]*'):
        try:rows.append(dict(tid=int(p.name),starttime=scx.proc_start(int(p.name)),affinity=sorted(os.sched_getaffinity(int(p.name))),policy=os.sched_getscheduler(int(p.name))))
        except ProcessLookupError:continue
    require(rows and all(r['affinity']==sorted(e['cpus']) and r['policy']==policy for r in rows),'CDH actual worker affinity/policy differs')
    return rows

def counters():
    v=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]));return sum(v),v[3]+v[4]

def readiness(out,baseline,cpus,after_warmup,remaining=lambda:180):
    end=time.monotonic()+min(180,remaining());rows=[]
    def sample():
        v=h.host(cpus);h.check_host(v,baseline);return dict(host=v,loadavg=os.getloadavg()[0],counters=counters(),monotonic_ns=time.monotonic_ns())
    def busy(a,b):
        total=b['counters'][0]-a['counters'][0];require(total>0,'CDH invalid CPU readiness sample');return 100*(1-(b['counters'][1]-a['counters'][1])/total)
    with Path(out).open('x')as f:
        while time.monotonic()<end:
            a=sample();require(time.monotonic()+5<=end,'CDH readiness deadline');time.sleep(5);b=sample();r=dict(first=a,second=b,busy_pct=busy(a,b))
            if after_warmup:
                require(time.monotonic()+5<=end,'CDH cooldown deadline');time.sleep(5);c=sample();r['third']=c;r['second_busy_pct']=busy(b,c)
                temps=[max(s['host']['temperature_c'].values())for s in [a,b,c]]
                ok=max(temps)<=55 and max(temps)-min(temps)<=2 and max(r['busy_pct'],r['second_busy_pct'])<=5
            else:ok=b['loadavg']<=1 and r['busy_pct']<=5
            r['ready']=ok;f.write(json.dumps(r)+'\n');f.flush();rows.append(r)
            if ok:return rows
    raise RuntimeError('CDH readiness/cooldown did not settle within original 180 seconds')

class ComparisonSession(h.SequentialSession):
    allowed_policies=('C','D','H')
    @property
    def controlled(self):return self.policy=='H'
    def __init__(self,checkpoint):
        super().__init__(checkpoint);self.policy=self.cp['policy'];self.comparison=read(self.out/'comparison.json');self.root_watch=None
    def remaining(self):
        require(self.monitor_error is None,'CDH host/root monitor failed: '+repr(self.monitor_error))
        require(not (self.out/'loader-exit.txt').exists(),'CDH root Guard/Loader exited before request completion')
        if self.root_watch is not None:
            poll=select.poll();poll.register(self.root_watch,select.POLLIN);require(not poll.poll(0),'CDH root Guard pidfd exited; no next request')
        return super().remaining()
    def validate(self):
        cp=self.cp;h.validate_mode(self.effective)
        require(self.policy in self.allowed_policies and cp['uid']==os.getuid()!=0 and os.sched_getscheduler(0)==0,'CDH invalid controller/policy')
        self.manifest=h.verify_bundle(self.root)
        require(sha(self.root/'h-manifest.json')==cp['manifest_sha256'] and sha(Path(cp['model']))==cp['model_sha256'],'CDH model/installation changed')
        assets.verify(Path(self.comparison['extension']),installed=True)
        authorization=subprocess.run(['/usr/bin/sudo','-k','-n',str(Path(self.comparison['extension'])/'broker'),'probe'],capture_output=True,text=True,timeout=10)
        save(self.out/'controller-fixed-auth.json',dict(returncode=authorization.returncode,stdout=authorization.stdout,stderr=authorization.stderr,cached_credentials_used=False))
        require(authorization.returncode==0 and authorization.stdout.strip()=='CDH_FIXED_BROKER_READY','Controller-context fixed authorization failed before server start; no password prompt')

        require(scx.proc_start(cp['owner_pid'])==int(cp['owner_start']) and cp['boot_id']==Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'CDH boot/owner changed')
        for n,d in cp['hashes'].items():require(sha(self.out/n)==d,'CDH prepared input changed')
        h.check_host(h.host(self.effective['cpus']),cp['host'])
        wanted='disabled'if self.policy=='C'else'enabled'
        require(scx.SCHED_EXT.read_text().strip()==wanted and not (self.out/'loader-exit.txt').exists(),'CDH policy state/readiness differs')
        if self.policy=='C':
            records=re.findall(r'^CDH_LINUX_GUARD_READY: (.+)$',(self.out/'loader.log').read_text(),re.M);require(len(records)==1,'C root Guard identity missing')
            proof=json.loads(records[0]);require(proof['owner_pid']==cp['owner_pid']and int(proof['owner_start'])==int(cp['owner_start']),'C root Guard owner changed')
            self.root_watch=os.pidfd_open(proof['pid']);require(scx.proc_start(proof['pid'])==int(proof['starttime'])and Path(f"/proc/{proof['pid']}").stat().st_uid==0,'C root Guard PID identity changed');self.remaining();save(self.out/'linux-guard-identity.json',proof)

        log=(self.out/'loader.log').read_text();require(('CDH_LINUX_GUARD_READY'if self.policy=='C'else'waiting for selected child')in log,'CDH loader/guard not ready')
    def start(self):
        self.validate();self.log=(self.out/'server.log').open('x')
        reserve=socket.socket();reserve.bind(('127.0.0.1',0));self.port=reserve.getsockname()[1];reserve.close()
        token=secrets.token_urlsafe(32);self.headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'};e=self.effective
        command=['taskset','-c',','.join(map(str,e['cpus']))]
        if self.policy!='C':command += [str(self.root/'llama_scx_child'),'--phase-register-socket',self.cp['socket'],'--']
        command += [str(self.root/'engine/bin/llama-server'),'--model',self.cp['model'],'--host','127.0.0.1','--port',str(self.port),'--threads',str(e['threads']),'--threads-batch',str(e['batch_threads']),'--threads-http',str(e['threads_http']),'--parallel','1','--ctx-size','8192','--batch-size','512','--ubatch-size','256','--n-gpu-layers','0','--no-warmup','--flash-attn','on','--no-ui','--offline','--perf','--no-kv-unified','--spec-type','none','--server-compute-profile-mode','phase',*runtime.mixed_prefill_arguments(e)]
        env=runtime.environment(type('Options',(),{'state_log':False,'worker_log':False})(),e,self.root/'engine');env['LLAMA_API_KEY']=token
        save(self.out/'server-command.json',dict(argv=command,env_keys=sorted(env),secret='EPHEMERAL_NOT_RECORDED'))
        self.process=subprocess.Popen(command,env=env,stdout=self.log,stderr=subprocess.STDOUT,start_new_session=True)
        if self.policy=='C':save(self.out/'linux-startup-process.json',dict(pid=self.process.pid,starttime=scx.proc_start(self.process.pid),exe=str(self.root/'engine/bin/llama-server')))
        self.wait_ready();server=dict(pid=self.pid,starttime=scx.proc_start(self.pid),exe=str(self.root/'engine/bin/llama-server'))
        save(self.out/'processes.json',dict(server=server,controller_pid=os.getpid()));require(Path(f'/proc/{self.pid}/exe').resolve()==Path(server['exe']),'CDH server executable differs')
        save(self.out/'workers-start.json',workers(self.pid,e));save(self.out/'libraries-start.json',self.verify_libraries());runtime.verify_effective((self.out/'server.log').read_text(),e)
        self.client=Client(self.cp['socket'],server,self.out,self.deadline)if self.controlled else NoPolicyControl()
        self.thread=threading.Thread(target=self.monitor,daemon=True);self.thread.start()
    def wait_ready(self):
        # Same reviewed health classifier/deadline for C/D/H. Only PID acquisition differs.
        with (self.out/'startup-health.jsonl').open('x')as f:
            while True:
                require(self.process.poll()is None,'CDH server/registration exited during startup')
                match=re.search(r'phase_uprobe_registered_tgid=(\d+)',(self.out/'server.log').read_text())
                pid=self.process.pid if self.policy=='C'else int(match[1])if match else None
                if pid is not None:
                    require(self.pid in (None,pid),'CDH startup identity changed');self.pid=pid;r=dict(monotonic_ns=time.monotonic_ns(),registered_tgid=pid)
                    try:
                        health=self.http('GET','/health');require(health=={'status':'ok'},'CDH unexpected health200');r.update(status=200,state='READY')
                    except h.HTTPStatusError as error:
                        r.update(status=error.status,state='LOADING'if error.loading_health()else'FAILED',body=error.body);f.write(json.dumps(r)+'\n');f.flush()
                        if not error.loading_health():raise
                    except ConnectionRefusedError:r['state']='LISTENER_NOT_READY';f.write(json.dumps(r)+'\n');f.flush()
                    else:f.write(json.dumps(r)+'\n');f.flush();return
                self.remaining();time.sleep(.05)
    def monitor(self):
        try:
            with (self.out/'host-samples.jsonl').open('x')as f:
                while not self.halt.is_set():
                    self.remaining()
                    value=h.host(self.effective['cpus']);h.check_host(value,self.cp['host']);workers(self.pid,self.effective)
                    require(not (self.out/'loader-exit.txt').exists(),'CDH root Guard/Loader ended during active session')
                    require(scx.SCHED_EXT.read_text().strip()==('disabled'if self.policy=='C'else'enabled'),'CDH actual scheduler changed')
                    f.write(json.dumps(value)+'\n');f.flush();self.halt.wait(1)
        except BaseException as error:
            self.monitor_error=error
            if self.connection and self.connection.sock:
                try:self.connection.sock.shutdown(socket.SHUT_RDWR)
                except OSError:pass
    def request(self,role):
        require(self.monitor_error is None,'CDH host monitor failed')
        if role=='measured':readiness(self.out/'after-warmup-cooldown.jsonl',self.cp['host'],self.effective['cpus'],True,self.remaining)
        self.remaining()  # Recheck Guard failure after cooldown, before the next request.
        payload=read(h.HERE/'frozen-request.json');before=time.monotonic_ns()
        def operation():
            start=time.monotonic_ns();r=self.http('POST','/completion',payload);wall=(time.monotonic_ns()-start)/1e6
            require(r['prompt']=='<｜begin▁of▁sentence｜>'+payload['prompt'],'CDH input fixture differs')
            require(r['tokens_evaluated']==r['timings']['prompt_n']==920 and r['tokens_predicted']==r['timings']['predicted_n']==128 and r['timings']['cache_n']==0 and r['stop_type']=='limit' and not r.get('truncated'),'CDH output/token/cache contract differs')
            save(self.out/(role+'-response.json'),r);return dict(http_ms=wall,response=r)
        result=run_request(self.client,role,operation)if self.controlled else operation()
        result['request_with_policy_control_ms']=(time.monotonic_ns()-before)/1e6
        save(self.out/(role+'-workers.json'),workers(self.pid,self.effective));save(self.out/(role+'-libraries.json'),self.verify_libraries())
        require(self.monitor_error is None,'CDH host monitor failed');return result
    def cleanup(self):
        errors=super().cleanup()
        if self.policy=='C':
            try:
                m=read(Path(self.comparison['extension'])/'manifest.json');cmd=['/usr/bin/sudo','-k','-n',str(Path(m['install_root'])/'broker'),'stop',self.comparison['token']]
                p=subprocess.run(cmd,capture_output=True,text=True,timeout=10);save(self.out/'linux-guard-stop.json',dict(argv=cmd,returncode=p.returncode,stdout=p.stdout,stderr=p.stderr));require(p.returncode==0,'CDH Linux root guard did not stop')
            except BaseException as error:errors.append('CDH Linux guard cleanup: '+repr(error))
        if self.root_watch is not None:os.close(self.root_watch);self.root_watch=None
        return errors

def verify_loader(out,policy,m,terminal=None):
    log=(out/'loader.log').read_text()
    if policy=='C':
        frames=re.findall(r'^CDH_LINUX_GUARD_FINAL: (.+)$',log,re.M);require(len(frames)==1,'CDH Linux guard final missing');v=json.loads(frames[0]);require(v['status']=='PASS'and v['samples']>0,'CDH Linux Guard failed');require('registered tgid='not in log and 'enabled (partial)'not in log,'Linux was attached');return v
    ids=re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$',log,re.M);require(len(ids)==1,'CDH object identity missing/duplicated');v=json.loads(ids[0]);digest=m['borrowed'][m['h_installation']+'/h.bpf.o']if policy=='H'else m['files']['d.bpf.o']
    require(v['policy']==('H'if policy=='H'else'D_PID_DIRECT')and v['object_sha256']==digest and len(v['programs'])==len({p['id']for p in v['programs']})==(12 if policy=='H'else 10),'CDH routed object differs')
    require('enabled (partial)'in log and 'disabled (unregistered from user space)'in log,'CDH attach/detach evidence missing')
    stats=read(out/'scheduler-stats.json');require(stats['live_monitor']['status']=='PASS'and not stats['live_monitor']['failures']and not stats['events_export_error'],'CDH FULL Guard failed')
    require(all(not any(r[k]for k in ['mask_violations','tracking_failures','events_dropped'])for r in stats['cpus']),'CDH mask/tracking failure')
    if policy=='H':h.validate_terminal(stats,terminal)
    else:require('H_PROBES_READY'not in log and 'H_TERMINAL_STATE'not in log and not list(out.glob('h-control-*.json')),'D contains H control/probes')
    return v

def execute(out):
    out=Path(out);save(out/'execution-started.json',dict(controller=os.getpid(),wall_ns=time.time_ns()));s=ComparisonSession(out);primary=None;errors=[];result=None
    try:
        s.start();rows=[s.request(role)for role in ['warmup-1','warmup-2','measured']];require(len({r['response']['content']for r in rows})==1,'CDH deterministic output mismatch');
        if s.policy!='C':
            from .backend import stats_off
            ids=re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$',(out/'loader.log').read_text(),re.M)
            require(len(ids)==1,'Loaded identity missing before statistics audit');stats_off(Path(s.comparison['extension']),out/'programs-after-requests.json',json.loads(ids[0]))
        s.client.stop()
        result=dict(status='REQUESTS_COMPLETE_PENDING_CLEANUP',policy=s.policy,rows=rows,process_cpu_time_s='NOT_AVAILABLE',migrations='NOT_AVAILABLE',strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED')
    except BaseException as error:primary=error
    finally:
        try:errors=s.cleanup()
        except BaseException as error:errors=[repr(error)]
        try:save(out/'cleanup.json',dict(status='FAIL'if errors else'PASS',errors=errors))
        except BaseException as error:errors.append('CDH cleanup evidence: '+repr(error))
    if primary is None and not errors:
        try:
            end=time.monotonic()+3
            while not (out/'loader-exit.txt').exists()and time.monotonic()<end:time.sleep(.05)
            require((out/'loader-exit.txt').read_text().split()==['0','0'],'CDH loader/tee failed')
            m=read(Path(s.comparison['extension'])/'manifest.json');terminal=read(out/'h-control-complete.json')['terminal']if s.controlled else None
            save(out/'loaded-object-identity.json',verify_loader(out,s.policy,m,terminal));result['status']='CDH_SESSION_PASS';save(out/'summary.json',result)
        except BaseException as error:primary=error
    if primary is not None or errors:
        save_preserving(out/'failure.json',dict(primary=None if primary is None else type(primary).__name__+': '+str(primary),cleanup=errors,retry='EXPLICIT_APPROVAL_ONLY'),primary)
        if primary:raise primary
        raise RuntimeError('CDH cleanup failed: '+repr(errors))
    return result
