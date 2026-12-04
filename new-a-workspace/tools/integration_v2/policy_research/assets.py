"""Build only two small policy objects/Loaders and one bounded native broker."""
import argparse,json,os,pathlib,re,shutil,struct,subprocess,uuid
from intel_experiment import read,save,sha,require,MODEL_SHA,run_logged
import runtime,scx
from hybrid import build,session
from hybrid.static import elf
from cdh import assets as cdh
# Isolated administrator code is part of this sealed source set; no collector
# or external research package is an execution dependency.
from .installer_entry import BOOTSTRAP
from . import admin,native,policies,plan,installer_entry,object_review
HERE=pathlib.Path(__file__).resolve().parent
RESERVE=512*2**20
RESULTS=128*2**20
ROOT_RESULTS=56*2*2**20  # <=2MiB per successful native export; failure spill uses reserve
SCRATCH=32*2**20
INSTALL=16*2**20

def sha_text(text):
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()

def sources():
    files=[p for p in HERE.glob('*')if p.suffix in ['.py','.c','.h','.json']]+[runtime.WORKSPACE/'scripts/new-a-policy-research.sh']
    return {str(p.relative_to(runtime.WORKSPACE)):sha(p)for p in files}

def verify(stage,installed=False):
    stage=pathlib.Path(stage);m=read(stage/'manifest.json')
    require(m['schema']in [1,2,3] and m['sources']==sources(),'Research source/receipt changed; new sealed preparation required')
    require(m['schema']<3 or m.get('compiled_contract')==1,'Compiled native contract required')
    installer_entry.verify(stage,m,installed)
    require(m.get('study')==policies.STUDY and m.get('arm_aliases')==policies.ALIASES,'Wrong study/slot aliases')
    require(all(m['static'][v]['name']==policies.CANDIDATES[v]['name']for v in 'FR'),'Wrong candidate definition')
    require(all(m['static'][v]['gate_encoding']==policies.CANDIDATES[v]['gate_encoding']for v in 'FR'),'Policy-private gate encoding differs')
    require(set(m['files'])==admin.FILES and m['limit']==plan.LIMITS['admissions']+m.get('initial_used',0),'File set/admission contract differs')
    root=pathlib.Path(m['install_root']);require(root.parent==build.INSTALL_BASE and re.fullmatch('npr-[0-9a-f]{32}',root.name),'Unsafe research root')
    require(m['rule']=='/etc/sudoers.d/llama-'+root.name and m['installer_sha256']==sha(HERE/'admin.py'),'Rule/installer changed')
    require(m['kernel']==os.uname().release and m['btf']==sha(scx.BTF)and m['boot']==pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'Kernel/BTF/boot changed')
    require(m['uid']==os.getuid() and m['allowed']==sorted(os.sched_getaffinity(0)),'UID/allowed mask changed')
    h=build.verify_bundle(pathlib.Path(m['borrowed']['h']['root']));cdh.verify(pathlib.Path(m['borrowed']['cdh']['root']),True)
    for item in m['borrowed'].values():admin.receipt(pathlib.Path(item['root']),item['receipt'],item['sha256'])
    for n,d in m['files'].items():require(not (stage/n).is_symlink()and sha(stage/n)==d,'Research payload differs: '+n)
    require((stage/'sudoers').read_bytes()==admin.rule_text(m)and (stage/'FINAL_INPUTS.sha256').read_text()==m['files']['broker']+'\n'+m['files']['sudoers']+'\n','Final receipt/rule differs')
    if m.get('compiled_contract')==1:admin.verify_binding(m,(stage/'broker').read_bytes())
    if installed and m.get('compiled_contract')==1:admin.verify_installed_check(stage,m)
    if installed:admin.receipt(stage,'manifest.json',sha(stage/'manifest.json'));admin.protected(pathlib.Path(m['install_root'])/'admission.json');require(read(stage/'admission.json')==admin.admission_receipt(m),'Partial/unreviewed installation')
    return m

def compile(output,hroot,extension,engine,model,parent_campaign=None,failed_campaign=None):
    plan.validate_plan();session.safe_boundary();h=build.verify_bundle(hroot);old=cdh.verify(extension,True);build.server_contract(engine)
    require(old['h_installation']==str(hroot)and sha(model)==MODEL_SHA,'Borrowed engine/model differs')
    require(shutil.disk_usage(output.parent).free>=RESERVE+RESULTS+ROOT_RESULTS+SCRATCH+INSTALL,'Insufficient build budget: '+str(RESERVE+RESULTS+ROOT_RESULTS+SCRATCH+INSTALL)+' bytes required')
    require(parent_campaign is not None,'Pinned completed parent campaign required')
    pc=read(parent_campaign/'protocol.json');pm=read(pathlib.Path(pc['stage'])/'manifest.json')
    require(sha(parent_campaign/'protocol.json')==read(parent_campaign/'protocol.sha256.json')['sha256'] and sha(pathlib.Path(pc['stage'])/'manifest.json')==pc['manifest_sha256'],'Parent seal differs')
    require(pm['study']=='prefill-selection-v1' and pm['arm_aliases']['R']=='T' and pm['static']['R']['source_sha256']==sha_text(policies.generate('R')),'Parent T identity differs')
    require(pm['borrowed']['h']['root']==str(hroot) and pm['engine']==str(engine) and pm['model_sha256']==MODEL_SHA,'Parent environment differs')
    parent_t=pathlib.Path(pm['install_root'])/'R.bpf.o';admin.receipt(pathlib.Path(pm['install_root']),'manifest.json',pc['manifest_sha256'])
    require(sha(parent_t)==pm['files']['R.bpf.o'],'Actual installed parent T object differs')
    inputs=sources();output.mkdir(parents=True,mode=0o700,exist_ok=False);inc=output/'include';inc.mkdir();shutil.copyfile(HERE/'lease.h',inc/'lease.h');shutil.copyfile(HERE/'install_checks.h',inc/'install_checks.h')
    root=build.INSTALL_BASE/('npr-'+uuid.uuid4().hex)
    with (inc/'vmlinux.h').open('x')as f:subprocess.run(['bpftool','btf','dump','file',str(scx.BTF),'format','c'],stdout=f,check=True,timeout=30)
    multi=subprocess.check_output(['cc','-dumpmachine'],text=True).strip();include=['-I'+str(p)for p in [inc,build.NATIVE,scx.CODE,scx.SCHEDULER_HEADERS,pathlib.Path('/usr/include')/multi]]
    deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256'
    common=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',*include,'-I'+str(deps),'-I'+str(deps.parent)]
    borrowed={str(hroot/n):d for n,d in h['files'].items()};borrowed[str(hroot/'h-manifest.json')]=sha(hroot/'h-manifest.json')
    for n,d in pm['files'].items():borrowed[str(pathlib.Path(pm['install_root'])/n)]=d
    borrowed[str(pathlib.Path(pm['install_root'])/'manifest.json')]=pc['manifest_sha256']
    for n,d in old['files'].items():borrowed[str(extension/n)]=d
    borrowed[str(extension/'manifest.json')]=sha(extension/'manifest.json')
    server=hroot/'engine/bin/llama-server';marker=hroot/'engine/bin/libllama-server-impl.so'
    def header(values):
        (inc/'engine-seal.h').write_text('#define H_SERVER_ELF '+json.dumps(str(server))+'\n#define H_MARKER_ELF '+json.dumps(str(marker))+'\nstatic const struct {const char *path,*sha256;} h_engine_assets[]={'+','.join('{'+json.dumps(k)+','+json.dumps(v)+'}'for k,v in values.items())+'};\n')
    baseline,br=elf(hroot/'h.bpf.o');static={}
    for variant in 'FR':
        src=output/(variant+'.bpf.c');src.write_text(policies.generate(variant));obj=output/(variant+'.bpf.o')
        run_logged(['clang','-target','bpf','-D__TARGET_ARCH_x86','-DNEW_A_DIAGNOSTICS','-g','-O2','-Wall','-Werror',*include,'-c',str(src),'-o',str(obj)],output/(variant+'-bpf-build.log'),120)
        sec,rel=elf(obj);allowed=['llama_select_cpu']
        if variant=='F':allowed.append('uprobe')
        changed=[n for n in baseline if (n.startswith('struct_ops/')or n in ['uprobe','uretprobe'])and(sec[n]!=baseline[n]or rel.get(n)!=br.get(n))]
        require(set(changed)<={n if n=='uprobe' else f'struct_ops/{n}'for n in allowed} and changed,'Candidate changed unrelated executable sections')
        differences=object_review.changed(parent_t,obj,added=('scan_idle_ring',)if variant=='F'else ())
        require(set(differences)==({'llama_select_cpu','h_decode_enter','scan_idle_ring'}if variant=='F'else set()),'Unexpected parent T function/relative relocation difference: '+str(differences))
        raw=subprocess.check_output(['bpftool','btf','dump','file',str(obj),'format','raw'],text=True)
        ops=raw.split("STRUCT 'sched_ext_ops'",1)[1].split('\n[',1)[0];bits=int(re.search(r"'flags' type_id=\d+ bits_offset=(\d+)",ops)[1]);require(struct.unpack_from('<Q',sec['.struct_ops.link'],bits//8)[0]==8,'PARTIAL flag differs')
        # State ABI and marker/call programs byte+relocation identical to H.
        normalize=lambda text:re.sub(r"type_id=\d+", "type_id=REF",text.split("STRUCT 'h_state'",1)[1].split("\n[",1)[0])
        require(normalize(raw)==normalize(subprocess.check_output(["bpftool","btf","dump","file",str(hroot/"h.bpf.o"),"format","raw"],text=True)),"H state size/member offsets changed")
        tool=inc/'open-object'
        if not tool.exists():run_logged(['cc','-O2','-Wall','-Wextra','-Werror','-I'+str(build.NATIVE),str(build.HERE/'tests/open_object.c'),'-o',str(tool),'-lbpf'],output/'open-build.log',30)
        opened=subprocess.check_output([str(tool),str(obj)],text=True);require('programs=12'in opened,'H-family program inventory changed')
        header(borrowed|{str(root/obj.name):sha(obj)})
        run_logged([*common,'-DNEW_A_DIAGNOSTICS','-DBPF_OBJECT_PATH='+json.dumps(str(root/obj.name)),'-DRUNTIME_OBJECT_SHA256='+json.dumps(sha(obj)),'-DRUNTIME_POLICY="H"','-DH_DECODE_ELF='+json.dumps(str((hroot/'engine/bin/libllama.so').resolve())),str(build.NATIVE/'loader.c'),str(deps/'sha256.c'),'-o',str(output/('loader-'+variant)),'-lbpf','-lelf','-lz'],output/(variant+'-loader-build.log'),120)
        dis=subprocess.check_output(['llvm-objdump-18','-dr',str(obj)],text=True);(output/(variant+'-disassembly.txt')).write_text(dis)
        static[variant]=dict(name=policies.CANDIDATES[variant]['name'],object_sha256=sha(obj),source_sha256=sha(src),loader_sha256=sha(output/('loader-'+variant)),changed_sections=changed,changed_functions_vs_parent_T=differences,gate_encoding=policies.CANDIDATES[variant]['gate_encoding'],function_summary=object_review.summary(obj),elf_and_semantic_core_relocations_checked=True,unchanged_state_struct_abi=True,programs=12,ops_flags=8,libbpf_open=opened.strip(),verifier='NOT_RUN')
    shutil.copyfile(extension/'topology.bin',output/'topology.bin')
    bpftool=pathlib.Path(shutil.which('bpftool')).resolve()
    held=borrowed|{str(root/n):sha(output/n)for n in ['F.bpf.o','R.bpf.o','loader-F','loader-R','topology.bin']}|{str(bpftool):sha(bpftool),str(scx.BTF):sha(scx.BTF),'/usr/bin/timeout':sha(pathlib.Path('/usr/bin/timeout'))}
    header(held);allowed=old['allowed_cpus'];cpus=old['effective']['cpus'];house=sorted(set(allowed)-set(cpus));require(house,'No housekeeping CPU')
    definitions=dict(CDH_ROOT=str(root),CDH_RULE='/etc/sudoers.d/llama-'+root.name,CDH_H_LOADER=str(hroot/'loader'),RESEARCH_F_LOADER=str(root/'loader-F'),RESEARCH_R_LOADER=str(root/'loader-R'),CDH_BPFTOOL=str(bpftool),CDH_KERNEL=os.uname().release,CDH_BOOT_ID=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip())
    (inc/'fixed.h').write_text('\n'.join('#define '+k+' '+json.dumps(v)for k,v in definitions.items())+f'\n#define CDH_UID {os.getuid()}\n#define CDH_HOUSEKEEPING {house[-1]}\n#define RESEARCH_LIMIT 56\nstatic const unsigned char cdh_selected[1024]={{'+','.join(str(int(c in cpus))for c in range(1024))+'};\nstatic const unsigned char cdh_allowed[1024]={'+','.join(str(int(c in allowed))for c in range(1024))+'};\n')
    src=output/'broker.c';src.write_text(native.generate((cdh.HERE/'broker.c').read_text(),str(extension)))
    run_logged([*common,str(src),str(deps/'sha256.c'),'-o',str(output/'broker')],output/'broker-build.log',120)
    m=dict(schema=3,compiled_contract=1,study=policies.STUDY,arm_aliases=policies.ALIASES,controller_head_at_build=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),uid=os.getuid(),install_root=str(root),rule='/etc/sudoers.d/llama-'+root.name,limit=56,kernel=os.uname().release,boot=definitions['CDH_BOOT_ID'],btf=sha(scx.BTF),allowed=allowed,installer_sha256=sha(HERE/'admin.py'),visudo_sha256=sha(pathlib.Path('/usr/sbin/visudo')),borrowed={'h':dict(root=str(hroot),receipt='h-manifest.json',sha256=sha(hroot/'h-manifest.json')),'cdh':dict(root=str(extension),receipt='manifest.json',sha256=sha(extension/'manifest.json')),'npr':dict(root=pm['install_root'],receipt='manifest.json',sha256=pc['manifest_sha256'])},engine=str(engine),model=str(model),model_sha256=MODEL_SHA,effective=old['effective'],host=session.host(cpus),static=static,sources=inputs,scope='CPU controlled sequential parallel1 only; native H control ABI; variant bound by object SHA256',verifier='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN')
    m['parent_T']=dict(protocol_sha256=sha(parent_campaign/'protocol.json'),head=pc['head'],manifest_sha256=pc['manifest_sha256'],source_sha256=pm['static']['R']['source_sha256'],object_sha256=pm['files']['R.bpf.o'],code_and_relocations_identical=True)
    if failed_campaign is not None:
        from .verifier_repair import bind
        bind(failed_campaign,output,m)
    (output/'sudoers').write_bytes(admin.rule_text(m));run_logged(['/usr/sbin/visudo','-cf',str(output/'sudoers')],output/'sudoers-check.log',30)
    m['files']={n:sha(output/n)for n in admin.FILES-{'FINAL_INPUTS.sha256'}}
    (output/'FINAL_INPUTS.sha256').write_text(m['files']['broker']+'\n'+m['files']['sudoers']+'\n');m['files']['FINAL_INPUTS.sha256']=sha(output/'FINAL_INPUTS.sha256')
    require(inputs==sources(),'Source changed while building')
    installer_entry.snapshot(output,m)
    save(output/'manifest.json',m)
    for n in [*m['files'],'manifest.json']:(output/n).chmod(0o755 if n in ['broker','loader-F','loader-R']else 0o644)
    verify(output);return m

def disk(stage,out):
    m=verify(stage);block=os.statvfs(out).f_frsize;logical=sum((stage/n).stat().st_size for n in m['files'])+(stage/'manifest.json').stat().st_size
    rounded=sum(((stage/n).stat().st_size+block-1)//block*block for n in [*m['files'],'manifest.json'])
    free=shutil.disk_usage(out).free
    return dict(actual_free_bytes=free,install_payload_bytes=logical,rounded_install_file_bytes=rounded,install_budget_bytes=INSTALL,maximum_user_results_allowance_bytes=RESULTS,root_diagnostics_allowance_bytes=ROOT_RESULTS,reserve_bytes=RESERVE,scratch_bytes=SCRATCH,minimum_before_run_bytes=INSTALL+RESULTS+ROOT_RESULTS+RESERVE,recommended_free_bytes=2*2**30,shortfall_bytes=max(0,INSTALL+RESULTS+ROOT_RESULTS+RESERVE-free),server_copies=0,model_copies=0)
