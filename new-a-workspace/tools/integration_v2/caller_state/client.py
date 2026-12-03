"""Bounded native collector IPC and shared ABI decoder; no kernel operations."""
import ctypes as C
import json,os,select,subprocess,time
from pathlib import Path
from hybrid.client import save,save_preserving
PREFIX='abi lock first_error last_error errors target process_cookie caller caller_cookie context generation active stopped phase fresh decode_seen depth call_phase call_generation since kind call_count prefill_enters prefill_returns decode_enters decode_returns request_prefill request_decode measured request_begin request_end last_event_ns'.split()
FAULT='committed event now generation kind since depth tid cookie left right state_valid'.split()
CALL_HEAD='generation ordinal measured begin end'.split()
CALL_TAIL='ins outs wakes duplicate_wakes left_clipped right_clipped initial_unknown'.split()
class Call(C.Structure):_fields_=[(n,C.c_uint64)for n in CALL_HEAD]+[('ns',C.c_uint64*6)]+[(n,C.c_uint64)for n in CALL_TAIL]
class Fault(C.Structure):_fields_=[(n,C.c_uint64)for n in FAULT]
class State(C.Structure):_fields_=[(n,C.c_uint64)for n in PREFIX]+[('fault',Fault),('calls',Call*6)]
KINDS=['unknown','scheduled_residence','wake_wait','preempt_wait','requeue_wait','sleep_block']
def decode(frame):
    if(frame['abi'],frame['state_size'],frame['calls_offset'],frame['call_size'])!=(1,C.sizeof(State),State.calls.offset,C.sizeof(Call)):raise ValueError('Collector ABI/offset differs')
    raw=bytes.fromhex(frame['state_hex'])
    if len(raw)!=C.sizeof(State):raise ValueError('Collector snapshot length differs')
    s=State.from_buffer_copy(raw);out={n:getattr(s,n)for n in PREFIX};out['fault']={n:getattr(s.fault,n)for n in FAULT};out['calls']=[]
    if s.call_count>6:raise ValueError('Collector call capacity exceeded')
    for c in s.calls[:s.call_count]:
        r={n:getattr(c,n)for n in CALL_HEAD+CALL_TAIL};r['times_ns']=dict(zip(KINDS,c.ns));r['runnable_wait_ns']=sum(c.ns[2:5]);r['nonexecution_ns']=sum(c.ns[2:]);r['duration_ns']=c.end-c.begin if c.end else None
        r['accounting_complete']=bool(c.end>=c.begin>0 and sum(c.ns)==c.end-c.begin and c.ns[0]==0)
        out['calls'].append(r)
    return out
def validate(frame,final=False):
    s=decode(frame)
    if frame['status']or frame['map_failures']or frame['snapshot_failure']or s['abi']!=1 or s['lock']or s['errors']or s['first_error']or s['last_error']:raise ValueError('Collector quality failure: '+str(s['fault']))
    if frame['action']=='END':
        calls=[c for c in s['calls']if c['generation']==s['generation']]
        if len(calls)!=2 or not all(c['accounting_complete']for c in calls):raise ValueError('Request per-call accounting incomplete')
    if final:
        if not(s['generation']==3 and s['stopped']and not s['active']and not s['depth']and s['prefill_enters']==s['prefill_returns']==6 and s['decode_enters']==s['decode_returns']==381):raise ValueError('Collector request/call coverage incomplete')
        if not(frame['links_closed']==frame['link_absence_verified']==6 and frame['fd_before']==frame['fd_after']and frame['owned_fds']==frame['owned_fds_closed']>=3):raise ValueError('Collector owned cleanup incomplete')
        for i,c in enumerate(s['calls']):
            if not(c['accounting_complete']and c['generation']==i//2+1 and c['ordinal']==i%2+1 and c['measured']==(i>=4)and c['left_clipped']==c['right_clipped']==1):raise ValueError('Per-call accounting/epoch differs')
            if i and s['calls'][i-1]['end']>c['begin']:raise ValueError('Call intervals overlap')
    return s
class Observer:
    def __init__(self,command,out,server,deadline,*,popen=None,expected_mock=False):
        self.out=Path(out);self.server=server;self.deadline=deadline;self.sequence=0;self.generation=0;self.ended=True;self.stopped=False;self.failed=False;self.closed=False;self.closing=False;self.buffer=b'';self.pidfd=None
        self.log=(self.out/'caller-collector.stderr.log').open('x');self.process=(popen or subprocess.Popen)(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,start_new_session=True)
        try:
            frame=self.receive(timeout=min(30,self.deadline-time.monotonic()));s=validate(frame)
            if frame['action']!='READY'or s['target']!=server['pid']or not s['since']:raise ValueError('Collector READY does not bind target or control probe')
            if frame['mock']!=expected_mock:raise ValueError('Collector mock/actual execution scope differs')
            if not expected_mock and not(len(set(frame['program_ids']))==len(set(frame['link_ids']))==6 and all(n>0 for n in frame['program_ids']+frame['link_ids']+frame['btf_ids'])):raise ValueError('Collector actual program/link identity incomplete')
            pid=frame['collector_pid'];self.pidfd=os.pidfd_open(pid)
            from scx import proc_start
            if proc_start(pid)!=frame['collector_ticks']or Path(f'/proc/{pid}').stat().st_uid!=(os.getuid()if expected_mock else 0):raise ValueError('Collector PID lifetime/UID differs')
        except BaseException as e:
            self.failed=True
            try:self.close()
            except BaseException as cleanup:save_preserving(self.out/'caller-start-cleanup-error.json',dict(primary=repr(e),cleanup=repr(cleanup)),e)
            raise
    def left(self):
        left=self.deadline-time.monotonic()
        if left<=0:raise TimeoutError('Collector cannot extend session deadline')
        return min(left,2)
    def receive(self,timeout=None):
        end=time.monotonic()+(self.left()if timeout is None else timeout)
        while b'\n'not in self.buffer:
            left=end-time.monotonic()
            if left<=0:raise TimeoutError('Collector ACK missing')
            if not select.select([self.process.stdout],[],[],left)[0]:raise TimeoutError('Collector ACK deadline')
            part=os.read(self.process.stdout.fileno(),8192)
            if not part:raise EOFError('Collector stdout EOF before ACK')
            self.buffer+=part
            if len(self.buffer)>32768:raise ValueError('Collector frame exceeds fixed limit')
        line,self.buffer=self.buffer.split(b'\n',1);frame=json.loads(line);self.sequence+=1;save(self.out/f'caller-frame-{self.sequence:03d}.json',frame);return frame
    def command(self,action,generation,measured=None):
        text=f'{action} {generation}'+(' '+str(measured)if measured is not None else'')+'\n'
        self.process.stdin.write(text.encode());self.process.stdin.flush();frame=self.receive()
        if frame['protocol']!=1 or frame['action']!=action or frame['generation']!=generation:raise ValueError('Collector ACK/action/generation differs')
        s=validate(frame,action=='STOP')
        if s['generation']!=generation or s['target']!=self.server['pid']:raise ValueError('Collector ACK target differs')
        return frame
    def begin(self,role):
        if self.failed or not self.ended or self.stopped:raise ValueError('Collector BEGIN outside safe boundary')
        roles=['warmup-1','warmup-2','measured']
        if self.generation>=3 or role!=roles[self.generation]:raise ValueError('Collector role/epoch mismatch')
        self.generation+=1;self.ended=False;self.command('BEGIN',self.generation,int(role=='measured'))
    def end(self):
        if self.ended:raise ValueError('Duplicate collector END')
        self.command('END',self.generation);self.ended=True
    def close(self):
        if self.closed:return
        self.closing=True
        errors=[];terminal=None
        try:
            if not self.failed and self.ended and self.generation==3 and self.process.poll()is None:
                terminal=self.command('STOP',3);self.stopped=True
            else:errors.append('Collector aborted/incomplete; not a valid diagnostic')
        except BaseException as e:errors.append(repr(e))
        finally:
            self.closed=True
            try:self.process.stdin.close()
            except BaseException as e:errors.append(repr(e))
            try:self.process.wait(timeout=20)
            except BaseException as e:errors.append('Collector not reaped within20s: '+repr(e))
            if self.process.poll()!=0:errors.append('Collector actual exit='+str(self.process.poll()))
            if self.pidfd is not None:
                if not select.select([self.pidfd],[],[],0)[0]:errors.append('Pinned native collector still alive after proxy exit')
                os.close(self.pidfd);self.pidfd=None
            if self.process.poll()is not None:
                remaining=self.buffer+self.process.stdout.read(65536)
                if remaining:
                    with (self.out/'caller-terminal-unconsumed.raw').open('xb')as f:f.write(remaining)
                self.process.stdout.close()
            self.log.close()
            save(self.out/'caller-cleanup.json',dict(status='FAIL'if errors else'PASS',errors=errors,exit_code=self.process.poll(),owned_links='VERIFIED_ABSENT'if terminal else'NOT_VERIFIED',global_links_FDs='NOT_VERIFIED',terminal=terminal))
        if errors:raise RuntimeError('Collector cleanup: '+repr(errors))
        save(self.out/'caller-complete.json',dict(status='CALLER_STATE_COMPLETE',state=validate(terminal,True),mock=terminal['mock'],scope='One verified caller only; no callback CPU cost or complete worker critical path'))
