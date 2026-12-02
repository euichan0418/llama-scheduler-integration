# SPDX-License-Identifier: GPL-2.0
"""Use the successful production Product/Supervisor, fixed noninteractive broker only."""
import json,math,os,re,select,signal,subprocess,time,uuid
from pathlib import Path
from intel_experiment import require,read,save,sha
from hybrid import session as h
from hybrid.one_terminal import Product,Supervisor
from . import assets,session

class ComparisonProduct(Product):
    @property
    def controlled(self):return self.policy=='H'
    def object_spec(self):
        m=read(self.extension/'manifest.json')
        return ('H',self.manifest['files']['h.bpf.o'],12)if self.policy=='H'else('D_PID_DIRECT',m['files']['d.bpf.o'],10)
    def __init__(self,configuration,require_terminal=True):
        super().__init__(configuration,require_terminal);self.policy=self.c['comparison_policy'];self.extension=Path(self.c['extension']);self.token=uuid.uuid4().hex
    def validate(self,out):
        super().validate(out);m=assets.verify(self.extension,installed=True)
        require(m['h_installation']==self.c['installation'],'Comparison borrowed server differs')
        require(not self.pending_update,'Comparison never silently updates H sources/native assets')
        require(self.policy in m.get('policies','CDH'),'Unknown comparison policy')
        save(out/'comparison-identity.json',dict(policy=self.policy,extension_sha256=sha(self.extension/'manifest.json'),contract_sha256=self.c['contract_sha256'],visit_id=self.c['visit_id'],token=self.token))
    def needs_update(self):return False
    def authentication_command(self,out):
        print('CDH_FIXED_AUTH_CHECK: generic H auth banner does not select argv; actual command is sudo -k -n fixed-broker probe, never a password prompt.',flush=True)
        return ['/usr/bin/sudo','-k','-n',str(self.extension/'broker'),'probe']
    def prepare_command(self,out,owner):
        return ['bash',str(self.w/'new-a-workspace/scripts/integration_v2.sh'),'cdh-session-prepare','--configuration',str(self.c['configuration_path']),'--extension',str(self.extension),'--owner-pid',str(owner),'--token',self.token,'--output',str(out/'checkpoint')]
    def preflight_command(self,out):return ['bash',str(self.w/'new-a-workspace/scripts/integration_v2.sh'),'cdh-preflight','--checkpoint',str(out/'checkpoint')]
    def loader_command(self,out):return ['/usr/bin/sudo','-k','-n',str(self.extension/'broker'),self.policy,self.token,str(os.getpid()),str(h.scx.proc_start(os.getpid()))]
    def controller_command(self,out):return ['bash',str(self.w/'new-a-workspace/scripts/integration_v2.sh'),'cdh-session-run','--checkpoint',str(out/'checkpoint')]
    def ready(self,out):
        log=(out/'checkpoint/loader.log').read_text()
        if self.policy=='C':
            if 'CDH_LINUX_GUARD_READY'not in log:return False
            require(h.scx.SCHED_EXT.read_text().strip()=='disabled','Linux scheduler is not disabled')
        else:
            if 'waiting for selected child'not in log or 'FULL_GUARD_MONITOR_READY'not in log:return False
            require(h.scx.SCHED_EXT.read_text().strip()=='enabled','Scheduler readiness signal without enabled state')
            ids=re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$',log,re.M);require(len(ids)==1,'Loaded identity missing or duplicate')
            identity=json.loads(ids[0]);name,digest,count=self.object_spec()
            require(identity['policy']==name and identity['object_sha256']==digest and len(identity['programs'])==count,'Wrong policy/object ready')
            stats_off(self.extension,out/'programs-before-requests.json',identity)
        save(out/'loader-ready.json',dict(status='READY',policy=self.policy,owner_pid=os.getpid(),mock=self.mock));return True
    def observe_owned(self,out,controller_pid):
        if self.policy!='C':super().observe_owned(out,controller_pid)
    def orphan_cleanup(self,out):
        errors=super().orphan_cleanup(out)
        early=out/'checkpoint/linux-startup-process.json'
        if self.policy!='C'or not early.exists():return errors
        saved=read(early);pid=saved['pid']
        require(Path(saved['exe'])==Path(self.c['installation'])/'engine/bin/llama-server','Early cleanup executable outside installed engine')
        try:fd=os.pidfd_open(pid)
        except ProcessLookupError:return errors
        try:
            try:same=(self.session.scx.proc_start(pid)==int(saved['starttime'])and Path(f'/proc/{pid}/exe').resolve()==Path(saved['exe'])and Path(f'/proc/{pid}').stat().st_uid==os.getuid())
            except FileNotFoundError:return errors
            if not same:return errors
            poll=select.poll();poll.register(fd,select.POLLIN)
            if not poll.poll(100):
                signal.pidfd_send_signal(fd,signal.SIGTERM)
                if not poll.poll(10000):signal.pidfd_send_signal(fd,signal.SIGKILL);require(poll.poll(5000),'Pinned early Linux server survived cleanup')
                errors.append('Forced pinned early Linux server cleanup; invalid sample')
        finally:os.close(fd)
        return errors

    def cleanup_audit(self,out,controller_started,loader_started):
        h.safe_boundary()
        if controller_started:require(read(out/'checkpoint/cleanup.json')['status']=='PASS','Comparison cleanup missing/failed')
        if loader_started:
            require((out/'checkpoint/loader-exit.txt').read_text().split()==['0','0'],'Root broker/tee cleanup failed')
            m=read(self.extension/'manifest.json');terminal=read(out/'checkpoint/h-control-complete.json')['terminal']if self.controlled and (out/'checkpoint/h-control-complete.json').exists()else None
            session.verify_loader(out/'checkpoint',self.policy,m,terminal)
            # Read-only global inventories via the same fixed broker, at disabled boundary.
            p=subprocess.run(['/usr/bin/sudo','-k','-n',str(self.extension/'broker'),'links'],capture_output=True,text=True,timeout=10)
            save(out/'links-after.json',dict(returncode=p.returncode,stdout=p.stdout,stderr=p.stderr));require(p.returncode==0,'Global link inventory unavailable')
            if self.policy!='C':
                identity=read(out/'checkpoint/loaded-object-identity.json')if (out/'checkpoint/loaded-object-identity.json').exists()else None
                if identity:
                    ids={r['id']for r in identity['programs']};links=json.loads(p.stdout)
                    require(not any(r.get('prog_id')in ids for r in links),'Owned BPF program link remains')
        return dict(sched_ext='disabled',global_link_inventory='COLLECTED',fd_scope='Owned process reap; no global FD inventory',mock=self.mock)
    def result_audit(self,out):return audit_visit(out,self.c)

class ComparisonSupervisor(Supervisor):
    def start_loader(self):
        deadline=getattr(self,'worker_deadline',None)
        if deadline is not None:
            # Root505s + bounded post-root30s fits worker600s + emergency390s.
            require(deadline-time.monotonic()>=145,'Insufficient unchanged worker/cleanup reserve before kernel load')
        super().start_loader()
    def collect(self):
        # Publish diagnostics before the existing 0/0 exit receipt; avoid controller read race.
        if all(n in self.children and self.children[n].poll()is not None for n in ['loader','tee']):
            cp=self.out/'checkpoint';path=cp/'scheduler-stats.json'
            if self.b.policy!='C'and not path.exists():
                frames=re.findall(r'^CDH_BROKER_DIAGNOSTICS: (.+)$',(cp/'loader.log').read_text(),re.M)
                if len(frames)==1:save(path,json.loads(frames[0]))
        super().collect()
    def signal_child(self,name,number,group=False):
        if name=='loader'and self.children[name].poll()is None:
            try:
                p=subprocess.run(['/usr/bin/sudo','-k','-n',str(self.b.extension/'broker'),'stop',self.b.token],capture_output=True,text=True,timeout=10)
                self.record('FIXED_BROKER_STOP',returncode=p.returncode,stderr=p.stderr)
                if p.returncode:self.errors.append(dict(stage='BROKER_STOP',message=p.stderr or 'Fixed broker stop failed; wait bounded root deadline'))
            except BaseException as error:self.errors.append(dict(stage='BROKER_STOP',message=repr(error)))
            return
        super().signal_child(name,number,group=group)

def stats_off(extension,out,identity):
    p=subprocess.run(['/usr/bin/sudo','-k','-n',str(extension/'broker'),'programs'],capture_output=True,text=True,timeout=10)
    save(out,dict(returncode=p.returncode,stdout=p.stdout,stderr=p.stderr));require(p.returncode==0,'Cannot verify Runtime Statistics OFF')
    rows={r['id']:r for r in json.loads(p.stdout)}
    require(all(r['id']in rows and rows[r['id']].get('run_cnt',0)==0 and rows[r['id']].get('run_time_ns',0)==0 for r in identity['programs']),'BPF Runtime Statistics active; do not measure')

def audit_visit(out,configuration,control_policy=None,control_verifier=None):
    out=Path(out);cp=out/'checkpoint';s=read(cp/'summary.json');policy=configuration['comparison_policy'];controlled=policy=='H'or control_policy==policy
    require(s['status']=='CDH_SESSION_PASS'and s['policy']==policy,'Session did not pass')
    require(read(cp/'cleanup.json')==dict(status='PASS',errors=[]),'Cleanup did not pass')
    require((cp/'loader-exit.txt').read_text().split()==['0','0'],'Loader/tee exit not clean')
    binding=read(cp/'comparison.json');require(binding['contract_sha256']==configuration['contract_sha256']and binding['visit_id']==configuration['visit_id']and binding['attempt']==str(out.resolve()),'Attempt/contract/visit binding differs')
    checkpoint=read(cp/'checkpoint.json');e=checkpoint['effective'];rows=[]
    require((e['threads'],e['batch_threads'],e['threads_http'],checkpoint['parallel'])==(4,8,8,1),'Saved resource configuration differs')
    require(e['scheduler']==('SCHED_OTHER'if policy=='C'else'SCHED_EXT'),'Saved scheduler routing differs')
    require(checkpoint['model']==configuration['model'] and checkpoint['manifest_sha256']==configuration['manifest_sha256'],'Saved model/engine receipt differs')
    for name,digest in checkpoint['hashes'].items():require(sha(cp/name)==digest,'Guard/topology bytes changed')
    argv=read(cp/'server-command.json')['argv']
    for flag,value in [('--threads','4'),('--threads-batch','8'),('--threads-http','8'),('--parallel','1'),('--ctx-size','8192'),('--batch-size','512'),('--ubatch-size','256'),('--n-gpu-layers','0')]:require(argv.count(flag)==1 and argv[argv.index(flag)+1]==value,'Server CLI differs: '+flag)
    require(('--phase-register-socket'in argv)==(policy!='C'),'Wrong selected-child route')
    hosts=[json.loads(l)for l in (cp/'host-samples.jsonl').read_text().splitlines()];require(hosts,'Host samples missing')
    for host in hosts:h.check_host(host,checkpoint['host']);require(max(host['temperature_c'].values())<=70,'Recorded temperature limit exceeded')
    cooldown=[json.loads(l)for l in (cp/'after-warmup-cooldown.jsonl').read_text().splitlines()];require(cooldown and cooldown[-1]['ready']is True,'Cooldown not validated')
    last=cooldown[-1];temps=[max(last[n]['host']['temperature_c'].values())for n in ['first','second','third']]
    require(0<=last['busy_pct']<=5 and 0<=last['second_busy_pct']<=5 and max(temps)<=55 and max(temps)-min(temps)<=2,'Saved cooldown outside contract')
    for role,row in zip(['warmup-1','warmup-2','measured'],s['rows'],strict=True):
        r=read(cp/(role+'-response.json'));require(r==row['response'],'Summary/raw response differs')
        measured_values=[row['http_ms'],row['request_with_policy_control_ms'],r['timings']['prompt_ms'],r['timings']['predicted_ms'],r['timings']['prompt_per_second'],r['timings']['predicted_per_second']]
        require(all(isinstance(x,(int,float))and math.isfinite(x)and x>0 for x in measured_values),'Nonpositive/nonfinite timing')
        require(r['tokens_evaluated']==r['timings']['prompt_n']==920 and r['tokens_predicted']==r['timings']['predicted_n']==128 and r['timings']['cache_n']==0 and r['stop_type']=='limit'and not r['truncated'],'Invalid tokens/cache/output')
        g=r['generation_settings'];require((g['seed'],g['temperature'],g['n_predict'],g['ignore_eos'],g['stream'])==(424242,0,128,True,False),'Sampling differs')
        ww=read(cp/(role+'-workers.json'));require(ww and all(v['affinity']==e['cpus']and v['policy']==(0 if policy=='C'else 7)for v in ww),'Saved worker proof differs')
        rows.append(dict(role=role,content_sha256=__import__('hashlib').sha256(r['content'].encode()).hexdigest(),http_ms=row['http_ms'],request_with_policy_control_ms=row['request_with_policy_control_ms'],prefill_ms=r['timings']['prompt_ms'],prefill_tps=r['timings']['prompt_per_second'],decode_ms=r['timings']['predicted_ms'],decode_tps=r['timings']['predicted_per_second']))
    require(len({r['content_sha256']for r in rows})==1,'Output text differs')
    m=read(Path(binding['extension'])/'manifest.json');terminal=read(cp/'h-control-complete.json')['terminal']if controlled else None
    session.verify_loader(cp,policy,m,terminal)
    process=read(cp/'processes.json')['server']
    if policy!='C':require(re.findall(r'^llama_scx: registered tgid=(\d+) uid=\d+$',(cp/'loader.log').read_text(),re.M)==[str(process['pid'])],'Actual registered server differs')
    if controlled:
        original=h.SequentialSession(cp);original.manifest=h.read(Path(configuration['installation'])/'h-manifest.json');original.pid=process['pid'];(control_verifier(original,terminal)if control_verifier else original.verify_loader(terminal))
        require(read(cp/'h-control-complete.json')['roles']==['warmup-1','warmup-2','measured'],'H roles differ')
        for n,a,g in [(1,'arm',1),(2,'disarm',1),(3,'arm',2),(4,'disarm',2),(5,'arm',3),(6,'disarm',3),(7,'stop',3)]:
            ack=read(cp/f'h-control-{n:03d}-{a}.json')['ack'];require(ack['status']==0 and ack['generation']==g and ack['action']==a.upper(),'H ACK sequence differs')
            state=ack['state'];require(not any(state[k]for k in ['gate','call_depth','first_error','last_error','error_count']),'H ACK has residual call/gate/error')
            for key in ['target_tgid','registered_starttime_ticks','registered_exe_device','registered_exe_inode']:require(state[key]==terminal[key],'H ACK registered identity changed')
            if a!='arm':require((state['request_prefill_enters'],state['request_prefill_returns'],state['request_decode_enters'],state['request_decode_returns'])==(2,2,127,127),'H frozen request call counts differ')
    return dict(status='CDH_RAW_REVALIDATED',policy=policy,rows=rows,request_process_cpu_time='NOT_AVAILABLE',migrations='NOT_AVAILABLE',performance_claim='NOT_EVALUATED')
