# SPDX-License-Identifier: GPL-2.0
"""Small comparison extension; borrows immutable verified H engine, never model copies."""
import json,os,pathlib,pwd,re,shutil,struct,subprocess,sys,uuid
from intel_experiment import require,sha,read,save,MODEL_SHA,run_logged
import runtime,scx
from hybrid import build,session
from hybrid.static import elf
from . import d_loader
HERE=pathlib.Path(__file__).resolve().parent
MiB=2**20
RESERVE=512*MiB
RESULT_BUDGET=64*MiB
INSTALL_BUDGET=16*MiB
BUILD_BUDGET=32*MiB
SUDOERS=pathlib.Path('/etc/sudoers.d')

def sources():
    files=[*HERE.rglob('*.py'),*HERE.rglob('*.c'),runtime.WORKSPACE/'scripts/integration_v2.sh']
    return {str(p.relative_to(runtime.WORKSPACE)):sha(p) for p in files}

def verify(stage, installed=False, *, study="CDH", source_snapshot=None):
    stage=pathlib.Path(stage);m=read(stage/'manifest.json')
    require(study in ['CDH','CHN']and m['schema']==1,'Unreviewed study/schema')
    if study=='CDH':require(m['policy_sources']['D']=='ef1a0d4b233aa29b7bcf9cfdb809e83c522c3082680a5ce8c6f9d224917323f5','Unreviewed D source')
    else:
        from chn.policy import validate_source
        require(m['policies']=='CHN'and m['policy_sources']==validate_source(),'Unreviewed candidate/parent source')
    root=pathlib.Path(m['install_root'])
    require(root.parent==build.INSTALL_BASE and re.fullmatch(study.lower()+'-[0-9a-f]{32}',root.name),'Unsafe extension root')
    require(pathlib.Path(m['rule'])==SUDOERS/('llama-'+study.lower()+'-'+root.name[4:]),'Unsafe sudo rule destination')
    extra={'d.bpf.o','loader-D'}if study=='CDH'else{'n.bpf.o','loader-N'}
    require(set(m['files'])==extra|{'broker','topology.bin','sudoers','FINAL_INPUTS.sha256'},'Unexpected installed file set')
    require(m['kernel']==os.uname().release and m['btf_sha256']==sha(scx.BTF),'Comparison kernel/BTF changed; rebuild')
    require(m['sources']==(source_snapshot or sources)(),'Comparison source changed; prepare a new contract')
    if os.geteuid()!=0:require(m['uid']==os.getuid()and m['allowed_cpus']==sorted(os.sched_getaffinity(0)),'Campaign UID/allowed CPU mask changed')
    borrowed=build.verify_bundle(pathlib.Path(m['h_installation']))
    require(sha(pathlib.Path(m['h_installation'])/'h-manifest.json')==m['h_manifest_sha256'],'Borrowed H receipt changed')
    for name,digest in m['files'].items():
        p=pathlib.Path(name)
        require(not p.is_absolute() and '..' not in p.parts and not (stage/p).is_symlink() and (stage/p).is_file() and sha(stage/p)==digest,'Extension asset differs: '+name)
    require((stage/'FINAL_INPUTS.sha256').read_text()==m['files']['broker']+'\n'+m['files']['sudoers']+'\n','Final broker/policy receipt differs')
    if installed:
        for p in [root,*root.parents,root/'manifest.json',*[root/n for n in m['files']]]:
            st=p.lstat();require(not p.is_symlink() and st.st_uid==0 and not st.st_mode&0o022,'Writable root asset')
        if os.geteuid()==0:require(sha(pathlib.Path(m['rule']))==m['files']['sudoers'],'Installed fixed sudo rule differs')
        # The protected /etc rule is validated by the fixed root broker probe, not bypassed or made readable.
    return m

def rule_text(root,rule,uid,policies="CDH"):
    require(policies in ["CDH","CHN"],"Unreviewed fixed policy set")
    name=pwd.getpwuid(uid).pw_name
    require(name.replace('_','').replace('-','').isalnum(),'Unsupported sudo user name')
    broker=str(root/'broker')
    # sudo 1.9.10+ regex arguments, native parser independently enforces types/limits.
    return (f'{name} ALL=(root) NOPASSWD: {broker} ^probe$, {broker} ^programs$, {broker} ^links$, '
            f'{broker} ^[{policies}] [0-9a-f]{{32}} [0-9]+ [0-9]+$, {broker} ^stop [0-9a-f]{{32}}$\n')

def compile_extension(output,installation,engine,model):
    session.safe_boundary();inputs=sources();h=build.verify_bundle(installation);build.server_contract(engine)
    require(sha(model)==MODEL_SHA,'Model differs')
    require(shutil.disk_usage(output.parent).free>=RESERVE+RESULT_BUDGET+INSTALL_BUDGET+BUILD_BUDGET,'Comparison needs 624 MiB free before build')
    output.mkdir(mode=0o700,parents=True,exist_ok=False);include=output/'include';include.mkdir()
    root=build.INSTALL_BASE/('cdh-'+uuid.uuid4().hex);rule=SUDOERS/('llama-cdh-'+root.name[4:])
    import argparse
    a=argparse.ArgumentParser();runtime.add_configuration(a);a.set_defaults(relaxed_host_checks=False,action='h-prepare')
    e=runtime.resolve(a.parse_args(['--resources','intel-hybrid-auto','--profile','unified-conservative','--policy','phase-fixed','--pool','roles','--transport','scalar']),h['engine']);e.update(parallel=1,scheduler='SCHED_EXT');session.validate_mode(e)
    plan=e['topology']['portable_plan'];tiers=[[c for c in group if c in e['cpus']]for group in plan['policy']['tiers']]
    require((e['threads'],e['batch_threads'],e['threads_http'])==(4,8,8) and list(map(len,tiers))==[4,4,0],'Approved 4/8 P4+E4 topology differs')
    allowed=sorted(os.sched_getaffinity(0));house=sorted(set(allowed)&set(plan['snapshot']['online_cpus'])-set(e['cpus']));require(house,'No separate control CPU')
    (output/'topology.bin').write_bytes(struct.pack('<5I3072I',0x4e455741,1,*map(len,tiers),*[c for t in tiers for c in t+[0]*(1024-len(t))]))
    for name,content in d_loader.sources().items():(include/name).write_text(content)
    with (include/'vmlinux.h').open('x')as f:subprocess.run(['bpftool','btf','dump','file',str(scx.BTF),'format','c'],stdout=f,check=True,timeout=30)
    inc=['-I'+str(p)for p in [include,build.NATIVE,scx.CODE,scx.SCHEDULER_HEADERS]]
    inc+=['-I/usr/include/'+subprocess.check_output(['cc','-dumpmachine'],text=True).strip()]
    dsource=HERE/'d.bpf.c';require(sha(dsource)=='ef1a0d4b233aa29b7bcf9cfdb809e83c522c3082680a5ce8c6f9d224917323f5','D provenance differs')
    run_logged(['clang','-target','bpf','-D__TARGET_ARCH_x86','-DNEW_A_DIAGNOSTICS','-g','-O2','-Wall','-Werror',*inc,'-c',str(dsource),'-o',str(output/'d.bpf.o')],output/'d-build.log',120)
    d,dr=elf(output/'d.bpf.o');hsections,hr=elf(installation/'h.bpf.o')
    unchanged=['llama_enqueue','llama_dispatch','llama_running','llama_stopping','llama_enable','llama_init','llama_exit','new_a_set_cpumask']
    for n in unchanged:
        section=next(k for k in d if k.endswith('/'+n));require(d[section]==hsections[section] and dr.get(section)==hr.get(section),'Common D/H callback differs: '+n)
    btf=subprocess.check_output(['bpftool','btf','dump','file',str(output/'d.bpf.o'),'format','raw'],text=True)
    ops=btf.split("STRUCT 'sched_ext_ops'",1)[1].split('\n[',1)[0]
    bits=int(re.search(r"'flags' type_id=\d+ bits_offset=(\d+)",ops)[1]);flags=struct.unpack_from('<Q',d['.struct_ops.link'],bits//8)[0]
    require(flags==8,'D must retain PARTIAL only')
    helper=include/'open-D';run_logged(['cc','-O2','-Wall','-Wextra','-Werror',str(HERE/'open_object.c'),'-o',str(helper),'-lbpf'],output/'open-build.log',30)
    run_logged([str(helper),str(output/'d.bpf.o')],output/'open-check.log',30)
    held={str(installation/n):digest for n,digest in h['files'].items()}
    held[str(installation/'h-manifest.json')]=sha(installation/'h-manifest.json')
    def seal_header(items):
        (include/'engine-seal.h').write_text('#define H_SERVER_ELF '+json.dumps(str(installation/'engine/bin/llama-server'))+'\n#define H_MARKER_ELF '+json.dumps(str(installation/'engine/bin/libllama-server-impl.so'))+'\nstatic const struct {const char *path,*sha256;} h_engine_assets[]={'+','.join('{'+json.dumps(n)+','+json.dumps(v)+'}'for n,v in items.items())+'};\n')
    held[str(root/'d.bpf.o')]=sha(output/'d.bpf.o');seal_header(held)
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256';cc=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',*inc,'-I'+str(deps),'-I'+str(deps.parent)]
    run_logged([*cc,'-DNEW_A_DIAGNOSTICS','-DBPF_OBJECT_PATH='+json.dumps(str(root/'d.bpf.o')),'-DRUNTIME_OBJECT_SHA256='+json.dumps(sha(output/'d.bpf.o')),'-DRUNTIME_POLICY="D_PID_DIRECT"',str(include/'loader.c'),str(deps/'sha256.c'),'-o',str(output/'loader-D'),'-lbpf','-lelf','-lz'],output/'d-loader-build.log',120)
    held[str(root/'loader-D')]=sha(output/'loader-D');held[str(root/'topology.bin')]=sha(output/'topology.bin')
    bpftool=pathlib.Path(shutil.which('bpftool')).resolve();held[str(bpftool)]=sha(bpftool);held[str(scx.BTF)]=sha(scx.BTF);held['/usr/bin/timeout']=sha(pathlib.Path('/usr/bin/timeout'));seal_header(held)
    (include/'fixed.h').write_text('\n'.join('#define '+k+' '+json.dumps(v)for k,v in {'CDH_ROOT':str(root),'CDH_RULE':str(rule),'CDH_D_LOADER':str(root/'loader-D'),'CDH_H_LOADER':str(installation/'loader'),'CDH_BPFTOOL':str(bpftool),'CDH_KERNEL':os.uname().release,'CDH_BOOT_ID':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()}.items())+f'\n#define CDH_UID {os.getuid()}\n#define CDH_HOUSEKEEPING {house[-1]}\nstatic const unsigned char cdh_selected[1024]={{'+','.join(str(int(c in e['cpus']))for c in range(1024))+'};\nstatic const unsigned char cdh_allowed[1024]={'+','.join(str(int(c in allowed))for c in range(1024))+'};\n')
    run_logged([*cc,str(HERE/'broker.c'),str(deps/'sha256.c'),'-o',str(output/'broker')],output/'broker-build.log',120)
    (output/'sudoers').write_text(rule_text(root,rule,os.getuid()))
    run_logged(['/usr/sbin/visudo','-cf',str(output/'sudoers')],output/'sudoers-check.log',30)
    files={n:sha(output/n) for n in ['d.bpf.o','loader-D','broker','topology.bin','sudoers']}
    (output/'FINAL_INPUTS.sha256').write_text(files['broker']+'\n'+files['sudoers']+'\n');files['FINAL_INPUTS.sha256']=sha(output/'FINAL_INPUTS.sha256')
    require(sources()==inputs,'Comparison source changed during build; preserve this attempt and rebuild')
    save(output/'manifest.json',dict(schema=1,kernel=os.uname().release,btf_sha256=sha(scx.BTF),install_root=str(root),rule=str(rule),uid=os.getuid(),allowed_cpus=allowed,files=files,sources=inputs,borrowed=held,h_installation=str(installation),h_manifest_sha256=sha(installation/'h-manifest.json'),engine=str(engine),model=str(model),model_sha256=MODEL_SHA,effective=e,host=session.host(e['cpus']),policy_sources={'D':sha(dsource),'H':sha(build.NATIVE/'h.bpf.c')},common_callbacks=unchanged,static_check=dict(status='STATIC_PASS_NOT_VERIFIER',D_programs=10,D_flags=flags,H_programs=12,no_H_maps_or_call_probes_in_D=True),native_inputs={str(p.relative_to(runtime.WORKSPACE)):sha(p)for p in [HERE/'assets.py',HERE/'broker.c',HERE/'d_loader.py',HERE/'open_object.c',HERE/'d.bpf.c']},verifier='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN'))
    verify(output)
    return root

def install(stage, verifier=verify, rule_factory=rule_text):
    require(os.getuid()==os.geteuid()==0,'Manual administrator installation only')
    m=verifier(stage);root=pathlib.Path(m['install_root']);rule=pathlib.Path(m['rule'])
    require(not root.exists() and not rule.exists(),'Never overwrite installed assets or sudo rule')
    for p in [root.parent,*root.parent.parents]:
        st=p.lstat();require(not p.is_symlink() and st.st_uid==0 and not st.st_mode&0o022,'Unsafe root chain')
    root.mkdir(mode=0o755)
    for name,digest in m['files'].items():
        data=(stage/name).read_bytes();require(__import__('hashlib').sha256(data).hexdigest()==digest,'Staging changed during install')
        with (root/name).open('xb')as f:f.write(data);f.flush();os.fsync(f.fileno())
        (root/name).chmod(0o555 if name in ['broker','loader-D','loader-N']else 0o444)
    save(root/'manifest.json',m);(root/'manifest.json').chmod(0o444)
    subprocess.run(['/usr/sbin/visudo','-cf',str(root/'sudoers')],check=True)
    # Final rule is installed last; an incomplete root is evidence, not an executable campaign.
    require((root/'sudoers').read_text()==rule_factory(root,rule,m['uid']),'Unreviewed sudo rule content')
    with rule.open('xb')as f:f.write((root/'sudoers').read_bytes());f.flush();os.fsync(f.fileno())
    rule.chmod(0o440);verifier(root,installed=True)
    return root

def reseal_controller(stage,verifier=verify,snapshot=sources):
    """Explicit uninstalled controller/test-only seal refresh; native producer immutable."""
    stage=pathlib.Path(stage);m=read(stage/'manifest.json')
    require(not pathlib.Path(m['install_root']).exists(),'Never reseal installed assets')
    require(m.get('native_inputs')and all(sha(runtime.WORKSPACE/n)==h for n,h in m['native_inputs'].items()),'Native input/build producer changed; rebuild required')
    require(m['kernel']==os.uname().release and m['btf_sha256']==sha(scx.BTF),'Kernel/BTF changed')
    for name,h in m['files'].items():require(sha(stage/name)==h,'Native/staged file changed')
    build.verify_bundle(pathlib.Path(m['h_installation']))
    before=sha(stage/'manifest.json');backup=stage/('manifest.before-'+before+'.json');save(backup,m)
    m['sources']=snapshot();m['controller_seal_update']=dict(from_sha256=before,native_assets='UNCHANGED')
    tmp=stage/('manifest-'+uuid.uuid4().hex+'.tmp');save(tmp,m);os.replace(tmp,stage/'manifest.json');verifier(stage)
    return sha(stage/'manifest.json')

def disk_budget(stage,results):
    stage=pathlib.Path(stage);m=read(stage/'manifest.json');free=shutil.disk_usage(results).free
    logical=sum((stage/n).stat().st_size for n in m['files'])+(stage/'manifest.json').stat().st_size
    block=os.statvfs(results).f_frsize
    rounded=sum(((stage/n).stat().st_size+block-1)//block*block for n in m['files'])+((stage/'manifest.json').stat().st_size+block-1)//block*block
    return dict(free_bytes=free,block_bytes=block,new_install_file_bytes=logical,new_install_rounded_file_bytes=rounded,borrowed_engine_bytes=sum((pathlib.Path(m['h_installation'])/n).stat().st_size for n in read(pathlib.Path(m['h_installation'])/'h-manifest.json')['files']if n.startswith('engine/')),model_copies=0,engine_copies=0,reserve_bytes=RESERVE,results_budget_bytes=RESULT_BUDGET,install_budget_bytes=INSTALL_BUDGET,build_scratch_budget_bytes=BUILD_BUDGET,required_before_build_bytes=RESERVE+RESULT_BUDGET+INSTALL_BUDGET+BUILD_BUDGET,required_before_run_bytes=RESERVE+RESULT_BUDGET+INSTALL_BUDGET,recommended_free_bytes=1024*MiB,minimum_satisfied=free>=RESERVE+RESULT_BUDGET+INSTALL_BUDGET,filesystem_metadata_is_reserved_not_exact_prediction=True)
