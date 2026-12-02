# SPDX-License-Identifier: GPL-2.0
"""Explicit study bindings reuse the completed CDH engine, not research launchers.

CLI processes hold the existing exclusive leases. Bindings are scoped/restored,
not persisted or selected from user code. Ordinary cdh-* defaults stay unchanged.
"""
import contextlib,json,re
from pathlib import Path
from intel_experiment import require,read
from hybrid import session as h
from cdh import campaign,backend,session,analysis,cli as common_cli
from . import assets
BASE_PRODUCT=backend.ComparisonProduct
BASE_SESSION=session.ComparisonSession
BASE_AUDIT=backend.audit_visit
BASE_VERIFY=session.verify_loader
ORDERS=['CHN','HNC','NCH','NHC','HCN','CNH']

def identity(out,m,policy):
    text=(out/'loader.log').read_text();frames=re.findall(r'^TOPOLOGY_DIRECT_OBJECT_IDENTITY: (.+)$',text,re.M);require(len(frames)==1,'Object identity missing/duplicate')
    proof=json.loads(frames[0]);programs=proof['programs'];digest=m['files']['n.bpf.o']if policy=='N'else m['borrowed'][m['h_installation']+'/h.bpf.o']
    require(proof['policy']==policy and proof['object_sha256']==digest and len(programs)==len({p['id']for p in programs})==len({p['symbol']for p in programs})==12 and all(type(p['id'])is int and p['id']>0 and p['btf_id']>0 for p in programs),'CHN exact policy/object/count identity differs')
    return proof

def verify_loader(out,policy,m,terminal=None):
    if policy!='N':return BASE_VERIFY(out,policy,m,terminal)
    proof=identity(out,m,policy);log=(out/'loader.log').read_text();stats=read(out/'scheduler-stats.json')
    require('enabled (partial)'in log and 'disabled (unregistered from user space)'in log,'N partial attach/detach missing')
    require(stats['live_monitor']['status']=='PASS'and not stats['live_monitor']['failures']and not stats['events_export_error'],'N FULL Guard failed')
    require(all(not any(r[k]for k in ['mask_violations','tracking_failures','events_dropped'])for r in stats['cpus']),'N mask/tracking failure')
    h.validate_terminal(stats,terminal);return proof

def verify_control(instance,terminal):
    out=instance.out;m=read(Path(read(out/'comparison.json')['extension'])/'manifest.json');identity(out,m,'N');log=(out/'loader.log').read_text()
    states=re.findall(r'^H_TERMINAL_STATE: (.+)$',log,re.M);require(len(states)==1 and json.loads(states[0])==terminal,'N terminal differs from STOP ACK')
    require(re.findall(r'^H_PROBES_READY: .+target=(\d+)$',log,re.M)==[str(instance.pid)],'N call probes target differs')
    require(f'registered tgid={instance.pid} uid={instance.cp["uid"]}'in log,'N registered identity differs')

def audit_visit(out,cfg):
    return BASE_AUDIT(out,cfg,control_policy='N',control_verifier=verify_control)if cfg['comparison_policy']=='N'else BASE_AUDIT(out,cfg)

def rename(argv):return ['chn-'+v[4:]if v.startswith('cdh-')else v for v in argv]
class Product(BASE_PRODUCT):
    def validate(self,out):
        assets.verify(self.extension,installed=True)
        super().validate(out)
    @property
    def controlled(self):return self.policy!='C'
    def object_spec(self):
        if self.policy=='N':return 'N',read(self.extension/'manifest.json')['files']['n.bpf.o'],12
        return super().object_spec()
    def prepare_command(self,*a):return rename(super().prepare_command(*a))
    def preflight_command(self,*a):return rename(super().preflight_command(*a))
    def controller_command(self,*a):return rename(super().controller_command(*a))
class Session(BASE_SESSION):
    allowed_policies=('C','H','N')
    @property
    def controlled(self):return self.policy!='C'
class Analysis:
    METRICS=analysis.METRICS
    @staticmethod
    def write(out,rows):return analysis.write(out,rows,policies='CHN')

@contextlib.contextmanager
def bindings():
    settings=[(campaign,'POLICIES','CHN'),(campaign,'PRIMARY','N-H'),(campaign,'ORDERS',ORDERS),(campaign,'assets',assets),(campaign,'analysis',Analysis),(backend,'assets',assets),(backend,'ComparisonProduct',Product),(backend,'audit_visit',audit_visit),(session,'assets',assets),(session,'ComparisonSession',Session),(session,'verify_loader',verify_loader),(common_cli,'assets',assets)]
    original=[(m,k,getattr(m,k))for m,k,v in settings]
    try:
        for m,k,v in settings:setattr(m,k,v)
        yield
    finally:
        for m,k,v in reversed(original):setattr(m,k,v)
