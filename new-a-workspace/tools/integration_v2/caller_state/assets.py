"""Separate immutable observer installation. Never copies or changes H/server/model."""
import ctypes,json,os,pwd,re,shutil,subprocess,uuid,hashlib
from pathlib import Path
import runtime,scx
from hybrid import build
from cdh import assets as existing
from intel_experiment import read,save,sha,require,MODEL_SHA
from . import client
HERE=Path(__file__).resolve().parent
FILES={'collector.bpf.o','collector','broker','sudoers','FINAL_INPUTS.sha256'}
PROGRAMS={'cps_marker','cps_enter','cps_return','cps_command_probe','cps_switch','cps_wakeup'}
REQUIRED_FREE=620756992
def sources():return {str(p.relative_to(runtime.WORKSPACE)):sha(p)for p in HERE.rglob('*')if p.suffix in ['.py','.c','.h']}
def verify(stage,installed=False,*,manifest=None):
    require(os.geteuid()!=0,'Source/provenance verification is normal-user only; use isolated administrator installer')
    stage=Path(stage);m=manifest if manifest is not None else read(stage/'manifest.json');root=Path(m['install_root'])
    require(m['schema']==2 and root.parent==build.INSTALL_BASE and re.fullmatch('cps-[a-f0-9]{32}',root.name),'Unsafe caller installation root')
    require(m['rule']=='/etc/sudoers.d/llama-'+root.name and set(m['files'])==FILES,'Caller file/rule contract differs')
    require(m['kernel']==os.uname().release and m['btf']==sha(scx.BTF)and m['boot']==Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'Caller kernel/BTF/boot changed')
    require(m['sources']==sources(),'Caller sources changed; rebuild/reseal before execution')
    runtime.SOURCE=Path(m['source_checkout']);build.server_contract(Path(m['engine']))
    require(m['provenance']==provenance(Path(m['engine'])),'User source revision/build provenance changed')
    build.verify_bundle(Path(m['h_installation']));existing.verify(Path(m['comparison_installation']),installed=True)
    require(sha(Path(m['h_installation'])/'h-manifest.json')==m['h_receipt']and sha(Path(m['comparison_installation'])/'manifest.json')==m['comparison_receipt'],'Borrowed receipts changed')
    require(set(m['abi']['programs'])==PROGRAMS and len(m['abi']['programs'])==6 and (m['abi']['state_size'],m['abi']['calls_offset'],m['abi']['call_size'])==(ctypes.sizeof(client.State),client.State.calls.offset,ctypes.sizeof(client.Call)),'Caller ABI/program list differs')
    for n,d in m['files'].items():require((stage/n).is_file()and not(stage/n).is_symlink()and sha(stage/n)==d,'Caller asset differs: '+n)
    expected=''.join(m['files'][n]+'\n'for n in ['broker','collector','collector.bpf.o','sudoers'])
    require((stage/'FINAL_INPUTS.sha256').read_text()==expected,'Final receipt generation order differs')
    if os.geteuid()!=0:require(m['uid']==os.getuid()and m['allowed']==sorted(os.sched_getaffinity(0)),'Caller UID/allowed mask changed')
    if installed:
        rule=Path(m['rule']);st=rule.lstat();require(not rule.is_symlink()and st.st_uid==0 and not st.st_mode&0o022,'Installed rule missing/unprotected; partial install is not reusable')
        for p in [root,*root.parents,root/'manifest.json',*[root/n for n in FILES]]:
            s=p.lstat();require(not p.is_symlink()and s.st_uid==0 and not s.st_mode&0o022,'Writable caller root asset')
        if os.geteuid()==0:require(sha(Path(m['rule']))==m['files']['sudoers'],'Installed caller rule differs')
    if not installed:
        from . import admin_install
        admin_install.validate(stage,sha(stage/'manifest.json'),m['sources'][admin_install.INSTALLER_KEY])
    return m
def build_stage(out,hroot,comparison,engine,model):
    inputs=sources();btf_before=sha(scx.BTF)
    require(not out.exists(),'Preserve existing build stage');h=build.verify_bundle(hroot);old=existing.verify(comparison,installed=True);build.server_contract(engine);require(sha(model)==MODEL_SHA,'Model differs')
    require(shutil.disk_usage(out.parent).free>=654311424,'624MiB build/safety/results reserve required')
    out.mkdir(mode=0o700);inc=out/'include';inc.mkdir();root=build.INSTALL_BASE/('cps-'+uuid.uuid4().hex)
    require((old['effective']['threads'],old['effective']['batch_threads'],old['effective']['threads_http'],old['effective']['parallel'])==(4,8,8,1),'Reviewed caller workload requires4/8/HTTP8/parallel1')
    with (inc/'vmlinux.h').open('x')as f:subprocess.run(['bpftool','btf','dump','file',str(scx.BTF),'format','c'],stdout=f,check=True)
    logs=[]
    def run(argv):
        r=subprocess.run(argv,capture_output=True,text=True);logs.append(dict(argv=argv,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr));save(out/'build-log.json',logs);require(r.returncode==0,'Caller build failed: '+r.stderr);return r.stdout
    run(['clang','-target','bpf','-D__TARGET_ARCH_x86','-O2','-g','-Wall','-Werror','-I'+str(inc),'-I/usr/include/'+subprocess.check_output(['cc','-dumpmachine'],text=True).strip(),'-c',str(HERE/'collector.bpf.c'),'-o',str(out/'collector.bpf.o')])
    fixed=dict(CPS_ROOT=str(root),CPS_RULE='/etc/sudoers.d/llama-'+root.name,CPS_OBJECT=str(root/'collector.bpf.o'),CPS_SERVER=str(hroot/'engine/bin/llama-server'),CPS_MARKER=str(hroot/'engine/bin/libllama-server-impl.so'),CPS_DECODE=str((hroot/'engine/bin/libllama.so').resolve()),CPS_KERNEL=os.uname().release,CPS_BOOT_LINE=Path('/proc/sys/kernel/random/boot_id').read_text(),CPS_BPFTOOL=str(Path(shutil.which('bpftool')).resolve()))
    held={str(hroot/n):d for n,d in h['files'].items()};held[str(hroot/'h-manifest.json')]=sha(hroot/'h-manifest.json');held[str(root/'collector.bpf.o')]=sha(out/'collector.bpf.o');held[fixed['CPS_BPFTOOL']]=sha(Path(fixed['CPS_BPFTOOL']));held['/usr/bin/timeout']=sha(Path('/usr/bin/timeout'))
    def header():
        content='\n'.join('#define '+k+' '+json.dumps(v)for k,v in fixed.items())+f'\n#define CPS_UID {os.getuid()}\n'
        content+='static const unsigned char cps_selected[1024] __attribute__((unused))={'+','.join(str(int(i in old['effective']['cpus']))for i in range(1024))+'};\n'
        content+='static const struct {const char*path,*sha256;} h_engine_assets[] __attribute__((unused))={'+','.join('{'+json.dumps(p)+','+json.dumps(d)+'}'for p,d in held.items())+'};\n'
        (inc/'fixed.h').write_text(content)
        (inc/'engine-seal.h').write_text('#define H_SERVER_ELF CPS_SERVER\n#define H_MARKER_ELF CPS_MARKER\n')
    header();deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    cc=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-Wno-unused-function','-I'+str(inc),'-I'+str(HERE),'-I'+str(build.NATIVE),'-I'+str(deps),'-I'+str(deps.parent)]
    run([*cc,str(HERE/'collector.c'),'-o',str(out/'collector'),'-lbpf'])
    held[str(root/'collector')]=sha(out/'collector');header()
    run([*cc,str(HERE/'broker.c'),str(deps/'sha256.c'),'-o',str(out/'broker')])
    run([*cc,str(HERE/'open.c'),'-o',str(inc/'open-only'),'-lbpf']);abi=json.loads(run([str(inc/'open-only'),str(out/'collector.bpf.o')]))
    require(set(abi['programs'])==PROGRAMS and len(abi['programs'])==6 and abi['maps']['states']['value_size']==ctypes.sizeof(client.State),'BPF/native state or program list differs')
    btf=run(['bpftool','btf','dump','file',str(out/'collector.bpf.o'),'format','raw'])
    state_btf=btf.split("STRUCT 'cps_state'",1)[1].split('\n[',1)[0]
    offsets={name:int(bits)//8 for name,bits in re.findall(r"'([^']+)' type_id=\d+ bits_offset=(\d+)",state_btf)}
    require(all(offsets[name]==getattr(client.State,name).offset for name,_ in client.State._fields_),'Actual BTF state field offsets differ from native/Python ABI')
    abi['btf_offsets']=offsets
    user=pwd.getpwuid(os.getuid()).pw_name;require(re.fullmatch('[a-zA-Z0-9_-]+',user),'Unsafe sudo user name');broker=str(root/'broker')
    (out/'sudoers').write_text(f'{user} ALL=(root) NOPASSWD: {broker} ^probe$, {broker} ^links$, {broker} ^programs$, {broker} ^observe [CH] [0-9]+ [0-9]+ [0-9]+ [0-9]+$\n')
    run(['/usr/sbin/visudo','-cf',str(out/'sudoers')]);files={n:sha(out/n)for n in FILES if n!='FINAL_INPUTS.sha256'}
    (out/'FINAL_INPUTS.sha256').write_text(''.join(files[n]+'\n'for n in ['broker','collector','collector.bpf.o','sudoers']));files['FINAL_INPUTS.sha256']=sha(out/'FINAL_INPUTS.sha256')
    require(sources()==inputs and sha(scx.BTF)==btf_before,'Source/BTF changed during build; preserve this stage and rebuild separately')
    toolchain={n:dict(path=str(Path(shutil.which(n)).resolve()),sha256=sha(Path(shutil.which(n)).resolve()))for n in ['cc','clang','bpftool']}
    m=dict(schema=2,provenance=provenance(engine),admin_tools={'visudo':sha(Path('/usr/sbin/visudo'))},install_root=str(root),rule=fixed['CPS_RULE'],files=files,sources=inputs,kernel=os.uname().release,btf=btf_before,boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),uid=os.getuid(),allowed=sorted(os.sched_getaffinity(0)),h_installation=str(hroot),h_receipt=sha(hroot/'h-manifest.json'),comparison_installation=str(comparison),comparison_receipt=sha(comparison/'manifest.json'),engine=str(engine),model=str(model),model_sha256=MODEL_SHA,source_checkout=str(runtime.SOURCE),abi=abi,toolchain=toolchain,effective=old['effective'],host=old['host'],actual_verifier='NOT_RUN',actual_attach='NOT_RUN',actual_inference='NOT_RUN')
    save(out/'manifest.json',m)
    for name in [*FILES,'manifest.json']:(out/name).chmod(0o755 if name in ['broker','collector']else 0o644)
    verify(out);return m
def provenance(engine):
    inputs=read(engine/'inputs.json');m=runtime.verify_build(engine)
    return dict(source_head=runtime.run_capture(['git','-C',str(runtime.SOURCE),'rev-parse','HEAD']),
        build_id=m['build_id'],build_source_revision=m['source_revision'],
        engine_manifest_sha256=sha(engine/'manifest.json'),engine_inputs_sha256=sha(engine/'inputs.json'))

# This is the entire code evaluated by privileged Python before approved source.
# -I removes cwd/user packages; verified bytes are executed without reopening them.
BOOTSTRAP = """import hashlib,os,stat,sys
p,h=sys.argv[1:3]
fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
with os.fdopen(fd,'rb')as f:
 s=os.fstat(f.fileno());b=f.read(1048577)
 if not stat.S_ISREG(s.st_mode) or s.st_mode&0o022 or len(b)>1048576 or hashlib.sha256(b).hexdigest()!=h:raise SystemExit('Administrator installer bytes changed')
sys.argv=[p,*sys.argv[3:]]
exec(compile(b,p,'exec'),{'__name__':'__main__','__file__':p,'VERIFIED_INSTALLER_SHA256':h})
"""
def administrator_command(stage,m,manifest_hash):
    require(sha(stage/'manifest.json')==manifest_hash,'Approved manifest changed before administrator handoff')
    installer=HERE/'admin_install.py';digest=m['sources']['tools/integration_v2/caller_state/admin_install.py']
    require(sha(installer)==digest and installer.stat().st_uid==os.getuid()and not installer.stat().st_mode&0o022,'Installer bytes/owner/mode differ from approved source')
    return ['/usr/bin/env','-i','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-c',BOOTSTRAP,str(installer),digest,
        '--stage',str(stage),'--manifest-sha256',manifest_hash,'--installer-sha256',digest]

def install(stage,expected_hash):
    raise RuntimeError('Legacy combined installer disabled; use sealed administrator_command from the normal-user runner')
