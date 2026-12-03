"""Explicit replacement of the pre-server failed broker; original evidence immutable."""
import copy,hashlib,json,os,re,shutil,subprocess,uuid
from pathlib import Path
from intel_experiment import read,save,sha,require,run_logged
import runtime,scx
from hybrid import build,session
from cdh import campaign
from . import assets,admin,native,policies

def prior(campaign_path):
    p=read(campaign_path/'protocol.json');l=read(campaign_path/'ledger.json')
    require(sha(campaign_path/'protocol.json')==read(campaign_path/'protocol.sha256.json')['sha256'],'Prior protocol seal differs')
    if not l['attempts']:
        require(not l['active']and not l['successes']and p.get('quota_origin')==1,'Never-entered replacement history differs')
        stage=Path(p['stage']);m=read(stage/'manifest.json');root=Path(m['install_root'])
        admin.receipt(root,'manifest.json',p['manifest_sha256'])
        require(m['schema']==2 and m['initial_used']==1 and m['limit']==52,'Not the failed52/initial1 installation')
        for name,digest in m['sources'].items():
            blob=subprocess.check_output(['git','show',p['head']+':new-a-workspace/'+name]);require(hashlib.sha256(blob).hexdigest()==digest,'Prior install source differs: '+name)
        header=(stage/'include/fixed.h').read_text();rule=json.loads(re.search(r'^#define CDH_RULE (.+)$',header,re.M)[1])
        require(rule!=m['rule']and rule==read(Path(m['borrowed']['npr']['root'])/'manifest.json')['rule'],'Not the exact stale rule binding')
        reports=[read(f)for f in campaign_path.glob('stage-admission-*.json')]
        require(len(reports)==1 and reports[0]['returncode']==70 and '"reason":"NATIVE_PRECONDITION"'in reports[0]['stderr']and '"line":122'in reports[0]['stderr'],'Prior native precondition failure differs')
        installs=[read(f)for f in campaign_path.glob('admin-*.json')];require(len(installs)==1 and installs[0]['returncode']==0 and installs[0]['manifest']==p['manifest_sha256'],'No successful prior installation proof')
        require(not (campaign_path/'attempts').exists(),'Never-entered campaign contains visit attempts')
        ancestor=m['preserved_campaign'];require(campaign.tree(Path(ancestor['path']))==read(Path(ancestor['tree'])) and sha(Path(ancestor['tree']))==ancestor['tree_sha256'],'Original failure evidence changed')
        require(not (root/'installation-check.json').exists(),'Unknown post-install checkpoint; audit separately')
        return p,l,dict(m['replacement'])
    require(not l['active']and l['successes']=={} and list(l['attempts'])==['functional-audit-C'],'Only the exact pre-server failed campaign is replaceable')
    attempt=Path(l['attempts']['functional-audit-C']);r=read(attempt/'supervisor-result.json');cp=attempt/'checkpoint'
    require(r['primary_error']['stage']=='PRODUCT_REQUEST'and 'ACTIVE_OR_PARTIAL_INSTALL'in r['primary_error']['message'],'Not this known admission defect')
    require(r['exit_codes']==dict(prepare=0,**{'preflight-before-auth':0,'authentication':0,'preflight-after-auth':0},loader=0,tee=0,controller=1),'Prior termination differs')
    require(read(cp/'cleanup.json')==dict(status='PASS',errors=[])and read(cp/'linux-guard-stop.json')['returncode']==0 and (cp/'loader-exit.txt').read_text().split()==['0','0'],'Prior cleanup evidence incomplete')
    require(not any((cp/n).exists()for n in ['server.log','processes.json','summary.json','warmup-1-response.json','measured-response.json']),'Server/request may have started; separate review required')
    log=(cp/'loader.log').read_text()
    ready=re.findall(r'^CDH_LINUX_GUARD_READY: (.+)$',log,re.M);end=re.findall(r'^CDH_LINUX_GUARD_FINAL: (.+)$',log,re.M)
    require(len(ready)==len(end)==1 and read(attempt/'links-after.json')['stdout'].strip()=='[]'and json.loads(end[0])['status']=='PASS','Prior Guard/link evidence differs')
    who=json.loads(ready[0]);token=read(cp/'comparison.json')['token'];require(not Path('/proc',str(who['pid'])).exists(),'Saved broker PID is present; inspect identity manually')
    return p,l,dict(token=token,broker_pid=who['pid'],broker_start=who['starttime'],expected_used=1)

def prepare(old_campaign,out):
    session.safe_boundary();p,l,replacement=prior(old_campaign);previous=Path(p['stage']);old=read(previous/'manifest.json');oldroot=Path(old['install_root'])
    admin.receipt(oldroot,'manifest.json',sha(previous/'manifest.json'))
    require(sha(oldroot/'manifest.json')==p['manifest_sha256'],'Prior installed manifest differs')
    for name,digest in old['sources'].items():
        blob=subprocess.check_output(['git','show',p['head']+':new-a-workspace/'+name]);require(hashlib.sha256(blob).hexdigest()==digest,'Historical source provenance differs: '+name)
    for v in 'FR':require(hashlib.sha256(policies.generate(v).encode()).hexdigest()==old['static'][v]['source_sha256'],'F/R policy changed during broker repair')
    build.server_contract(Path(old['engine']));require(sha(Path(old['model']))==old['model_sha256'],'Model changed');session.check_host(session.host(old['effective']['cpus']),old['host'])
    require(shutil.disk_usage(out.parent).free>=assets.RESERVE+assets.RESULTS+assets.ROOT_RESULTS+assets.INSTALL+assets.SCRATCH,'Disk reserve unavailable')
    out.mkdir(parents=True,mode=0o700,exist_ok=False);inc=out/'include';inc.mkdir();root=build.INSTALL_BASE/('npr-'+uuid.uuid4().hex)
    for n in ['F.bpf.o','R.bpf.o','loader-F','loader-R','topology.bin']:shutil.copyfile(oldroot/n,out/n)
    for n in ['fixed.h','engine-seal.h']:shutil.copyfile(previous/'include'/n,inc/n)
    shutil.copyfile(assets.HERE/'lease.h',inc/'lease.h')
    text=(inc/'fixed.h').read_text().replace(str(oldroot),str(root));text=native.rebind_header(text,root,admin.RULE_BASE/('llama-'+root.name),52,1);(inc/'fixed.h').write_text(text)
    shutil.copyfile(assets.HERE/'install_checks.h',inc/'install_checks.h')
    seal=(inc/'engine-seal.h').read_text();a=seal.index('h_engine_assets[]={')+len('h_engine_assets[]={');end=seal.index('};',a)
    pairs=json.loads('['+seal[a:end].replace('{','[').replace('}',']')+']')
    pairs += [[str(oldroot/n),d]for n,d in old['files'].items()]+[[str(oldroot/'manifest.json'),sha(oldroot/'manifest.json')]]
    # Old policy Loaders still refer to immutable old object paths. The new broker
    # and install hardlinks reuse those exact bytes; no policy/runtime rebuild.
    (inc/'engine-seal.h').write_text(seal[:a]+','.join('{'+json.dumps(k)+','+json.dumps(v)+'}'for k,v in pairs)+seal[end:])
    source=native.generate((assets.cdh.HERE/'broker.c').read_text(),old['borrowed']['cdh']['root'])
    # Retain the original shared CDH fence AND the failed namespace fence.
    anchor='int quota=open(CDH_ROOT "/run/quota"'
    extra='int failed_lock=open('+json.dumps(str(oldroot/'run/active.lock'))+',O_RDWR|O_NOFOLLOW|O_CLOEXEC);if(failed_lock<0||flock(failed_lock,LOCK_EX|LOCK_NB))return FAIL("REPLACED_BROKER_ACTIVE");'
    require(source.count(anchor)==1,'Admission fence anchor changed');source=source.replace(anchor,extra+anchor)
    (out/'broker.c').write_text(source);deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    cmd=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',*['-I'+str(x)for x in [inc,build.NATIVE,scx.CODE,scx.SCHEDULER_HEADERS,deps,deps.parent]],str(out/'broker.c'),str(deps/'sha256.c'),'-o',str(out/'broker')]
    run_logged(cmd,out/'broker-build.log',120)
    m=copy.deepcopy(old);m.update(schema=3,compiled_contract=1,controller_head_at_build=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),sources=assets.sources(),install_root=str(root),rule='/etc/sudoers.d/llama-'+root.name,initial_used=1,limit=52,installer_sha256=sha(assets.HERE/'admin.py'),active_lease_protocol=1)
    original=Path(replacement.get('root',str(oldroot)));replacement['root']=str(original);m['replacement']=replacement
    m['borrowed']['npr']=dict(root=str(original),receipt='manifest.json',sha256=sha(original/'manifest.json'))
    m['quiescent_replacements']=list(old.get('quiescent_replacements',[]))
    if oldroot!=original:m['quiescent_replacements'].append(dict(root=str(oldroot),manifest_sha256=sha(oldroot/'manifest.json'),expected_used=1))
    m['hardlinks']={n:str(original/n)for n in ['F.bpf.o','R.bpf.o','loader-F','loader-R']}
    m['history']=dict(used_seconds=l['used_seconds'],segments=l['segments']or[dict(segment='prior-pre-server-failure',elapsed=l['used_seconds'],completed=[])],prior_attempts=1)
    saved=out/'preserved-tree.json';save(saved,campaign.tree(old_campaign));m['preserved_campaign']=dict(path=str(old_campaign),protocol_sha256=sha(old_campaign/'protocol.json'),tree=str(saved),tree_sha256=sha(saved),completed_reused=0,reason='BROKER_INSTALL_BINDING_FIX_NO_NEW_VISIT',ancestors=([old['preserved_campaign']]if old.get('preserved_campaign')else[]))
    (out/'sudoers').write_bytes(admin.rule_text(m));run_logged(['/usr/sbin/visudo','-cf',str(out/'sudoers')],out/'sudoers-check.log',30)
    m['files']={n:sha(out/n)for n in admin.FILES-{'FINAL_INPUTS.sha256'}};(out/'FINAL_INPUTS.sha256').write_text(m['files']['broker']+'\n'+m['files']['sudoers']+'\n');m['files']['FINAL_INPUTS.sha256']=sha(out/'FINAL_INPUTS.sha256')
    assets.installer_entry.snapshot(out,m)
    save(out/'manifest.json',m)
    for n in [*m['files'],'manifest.json']:(out/n).chmod(0o755 if n in ['broker','loader-F','loader-R']else 0o644)
    assets.verify(out);return m
