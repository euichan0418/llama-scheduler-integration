"""Normal-user preparation and immutable parent evidence verification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import uuid
import runtime,scx
from intel_experiment import read,save,sha,require
from hybrid import build
from caller_state import assets,runner
from cdh import assets as cdh_assets
from . import admin,native
HERE=Path(__file__).resolve().parent


def sources():
    return {str(p.relative_to(runtime.WORKSPACE)):sha(p) for p in HERE.glob('*.py')}


def parent_audit(parent, expected=None):
    p=read(parent/'protocol.json');p['sha256']=sha(parent/'protocol.json');l=read(parent/'ledger.json')
    require(p['sha256']==read(parent/'protocol.sha256.json')['sha256'] and p['comparison'] and p['time_gate_approved'], 'Unsealed/unapproved parent comparison')
    require(not l['active'] and len(l['successes'])==17 and len(l['attempts'])==18, 'Unexpected parent progress; no inferred retry')
    failed=set(l['attempts'])-set(l['successes']);require(failed=={'block-3-H_ON'}, 'Only the reviewed preload failure is eligible')
    failure=parent/'attempts/block-3-H_ON/execution';r=read(failure/'supervisor-result.json')
    require(r['primary_error']==dict(stage='WAIT_READY',type='RuntimeError',message='Loader exited before readiness: 70') and r['exit_codes']['loader']==70 and r['exit_codes']['tee']==0 and r['product_failure'] is None and r['result'] is None and 'controller' not in r['owned_pids'], 'Not the reviewed pre-controller failure')
    require((failure/'checkpoint/loader.log').read_bytes()==b'' and not (failure/'checkpoint/processes.json').exists() and not (failure/'checkpoint/summary.json').exists(), 'Request/server may have started; manual cleanup review required')
    oldtree=runner.tree(parent)
    good=[]
    for v in p['schedule']:
        if v['id'] in l['successes']:
            result=runner.completed(Path(l['successes'][v['id']]),p,v)
            good.append(dict(visit=v['id'],condition=v['condition'],stage=v['stage'],path=l['successes'][v['id']],seal=sha(Path(l['successes'][v['id']])/'complete-seal.json'),audit=result['status']))
    remain=[v for v in p['schedule'] if v['id'] not in l['successes']]
    require(len(remain)==7 and ''.join(v['condition'][0] for v in remain)=='HCCHCHC', 'Remaining sealed order differs')
    require(runner.tree(parent)==oldtree, 'Read-only parent audit changed evidence')
    if expected is not None:require(oldtree==expected,'Parent evidence changed since amendment')
    return p,l,good,remain,oldtree


def verify(stage):
    m=read(stage/'manifest.json');require(m['sources']==sources() and m['installer_sha256']==sha(HERE/'admin.py'),'Recovery source changed; make a new stage')
    require(m['kernel']==os.uname().release and m['boot']==Path('/proc/sys/kernel/random/boot_id').read_text().strip() and m['btf']==sha(scx.BTF),'Kernel/boot/BTF changed')
    require(m['sequence']=='HCCHCHC' and m['limit']==7 and set(m['files'])==admin.FILES,'Grant inventory changed')
    for n,h in m['files'].items():require(not(stage/n).is_symlink() and sha(stage/n)==h,'Grant file changed: '+n)
    require((stage/'sudoers').read_bytes()==admin.rule_text(m) and (stage/'FINAL_INPUTS.sha256').read_text()==m['files']['broker']+'\n'+m['files']['sudoers']+'\n','Receipt/rule mismatch')
    cps=Path(m['borrowed']['cps']['root']);a=assets.verify(cps,True)
    for k in ['h','cdh','cps']:
        b=m['borrowed'][k];require(sha(Path(b['root'])/b['receipt'])==b['sha256'],'Borrowed receipt changed')
    require(a['comparison_installation']==m['borrowed']['cdh']['root'] and a['h_installation']==m['borrowed']['h']['root'],'Borrowed relation differs')
    return m,a


def prepare(parent,out,caller_stage):
    require(os.getuid()!=0 and not out.exists(),'Normal user, new output directory only')
    p,l,good,remaining,tree=parent_audit(parent)
    cps=Path(read(Path(l['successes'][good[0]['visit']])/'configuration.json')['caller_state']['installation'])
    a=assets.verify(cps,True);assets.verify(caller_stage)
    require(sha(caller_stage/'manifest.json')==sha(cps/'manifest.json'),'User staging and installed collector manifest differ')
    oldroot=Path(a['comparison_installation']);c=cdh_assets.verify(oldroot,True)
    require(p['manifest']==sha(cps/'manifest.json') and p['source_identity']==assets.sources(),'Measurement source/collector seal changed')
    require(shutil.disk_usage(out.parent).free>=620756992,'592MiB unchanged reserve required')
    out.mkdir(mode=0o700);stage=out/'stage';stage.mkdir(mode=0o700);inc=stage/'include';inc.mkdir()
    root=build.INSTALL_BASE/('cgr-'+uuid.uuid4().hex);rule=Path('/etc/sudoers.d')/('llama-'+root.name)
    # Splice only the exact reviewed production broker; never select by mtime/name.
    source=runtime.WORKSPACE/'tools/integration_v2/cdh/broker.c'
    require(sha(source)==c['sources']['tools/integration_v2/cdh/broker.c'],'Parent native source differs')
    generated=native.generate(source.read_text(),str(oldroot),'HCCHCHC');(inc/'broker.c').write_text(generated)
    cp=read(parent/'attempts/block-3-H_ON/execution/comparison-identity.json')
    m=dict(schema=1,uid=os.getuid(),kernel=os.uname().release,boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),btf=sha(scx.BTF),sources=sources(),installer_sha256=sha(HERE/'admin.py'),install_root=str(root),rule=str(rule),sequence='HCCHCHC',limit=7,failed_token=cp['token'],parent_protocol=p['sha256'],borrowed={
        'h':dict(root=a['h_installation'],receipt='h-manifest.json',sha256=a['h_receipt']),
        'cdh':dict(root=str(oldroot),receipt='manifest.json',sha256=a['comparison_receipt']),
        'cps':dict(root=str(cps),receipt='manifest.json',sha256=sha(cps/'manifest.json'))})
    vals=dict(CDH_ROOT=str(root),CDH_RULE=str(rule),CDH_D_LOADER=str(oldroot/'loader-D'),CDH_H_LOADER=str(Path(a['h_installation'])/'loader'),CDH_BPFTOOL=str(Path(shutil.which('bpftool')).resolve()),CDH_KERNEL=m['kernel'],CDH_BOOT_ID=m['boot'],CGR_SEQUENCE=m['sequence'])
    housekeeping=sorted(set(a['allowed'])-set(a['effective']['cpus']))[-1]
    text='\n'.join('#define '+k+' '+json.dumps(v) for k,v in vals.items())+f'\n#define CGR_LIMIT 7\n#define CDH_UID {os.getuid()}\n#define CDH_HOUSEKEEPING {housekeeping}\n'
    text+='static const unsigned char cdh_selected[1024]={'+','.join(str(int(i in a['effective']['cpus'])) for i in range(1024))+'};\n'
    text+='static const unsigned char cdh_allowed[1024]={'+','.join(str(int(i in a['allowed'])) for i in range(1024))+'};\n';(inc/'fixed.h').write_text(text)
    held=dict(c['borrowed']);held[str(oldroot/'manifest.json')]=sha(oldroot/'manifest.json')
    for kind,item in m['borrowed'].items():
        rr=Path(item['root']);mm=read(rr/item['receipt']);held[str(rr/item['receipt'])]=item['sha256'];held.update({str(rr/n):h for n,h in mm['files'].items()})
    hroot=Path(a['h_installation'])
    (inc/'engine-seal.h').write_text('#define H_SERVER_ELF '+json.dumps(str(hroot/'engine/bin/llama-server'))+'\n#define H_MARKER_ELF '+json.dumps(str(hroot/'engine/bin/libllama-server-impl.so'))+'\nstatic const struct {const char*path,*sha256;} h_engine_assets[]={'+','.join('{'+json.dumps(k)+','+json.dumps(v)+'}' for k,v in held.items())+'};\n')
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    args=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',*['-I'+str(x) for x in [inc,build.NATIVE,scx.CODE,scx.SCHEDULER_HEADERS,deps,deps.parent]],str(inc/'broker.c'),str(deps/'sha256.c'),'-o',str(stage/'broker')]
    r=subprocess.run(args,capture_output=True,text=True);save(stage/'build.json',dict(argv=args,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr));require(r.returncode==0,'Continuation native build failed: '+r.stderr)
    (stage/'sudoers').write_bytes(admin.rule_text(m));r=subprocess.run(['/usr/sbin/visudo','-cf',str(stage/'sudoers')],capture_output=True,text=True);save(stage/'rule-check.json',dict(returncode=r.returncode,stdout=r.stdout,stderr=r.stderr));require(r.returncode==0,'Rule syntax failed')
    m['files']={n:sha(stage/n) for n in ['broker','sudoers']};(stage/'FINAL_INPUTS.sha256').write_text(m['files']['broker']+'\n'+m['files']['sudoers']+'\n');m['files']['FINAL_INPUTS.sha256']=sha(stage/'FINAL_INPUTS.sha256');m['generated_c_sha256']=sha(inc/'broker.c');save(stage/'manifest.json',m)
    for name in [*m['files'],'manifest.json']:(stage/name).chmod(0o755 if name=='broker' else 0o644)
    save(out/'parent-tree.json',tree);save(out/'revalidated-parent.json',good)
    amendment=dict(schema=1,caller_stage=str(caller_stage.resolve(strict=True)),parent=str(parent),parent_protocol=p['sha256'],parent_head=p['head'],source_identity=p['source_identity'],manifest=p['manifest'],stage=str(stage),stage_sha256=sha(stage/'manifest.json'),remaining=remaining,retained=len(good),failed_visit='block-3-H_ON',prior_attempts=len(l['attempts']),prior_segments=l['segments'],prior_used_seconds=l['used_seconds'],time_gate_approved=p['time_gate_approved'],limits=p['limits'],diagnostic_wall_limit_s=p['diagnostic_wall_limit_s'],measurement_change=False,native_change='Finite pre-load admission / failure reporting only; existing H/CPS Loader and objects reused',chronology='Block 3 position 1 precedes an interruption; resumed positions preserve order but not temporal adjacency',strict_acceptance='FAILED',safety_verdict='FAIL',overhead_review='REQUIRED')
    save(out/'amendment.json',amendment);save(out/'amendment.sha256.json',dict(sha256=sha(out/'amendment.json')))
    verify(stage);require(runner.tree(parent)==tree,'Parent evidence changed during preparation')
    print('CGR_PREPARED_ROOT_ADMISSION_NOT_RUN '+str(out),flush=True)
    return amendment
