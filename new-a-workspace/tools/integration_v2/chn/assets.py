# SPDX-License-Identifier: GPL-2.0
"""N-only native extension; borrow measured H/server, preserve all existing installs."""
import json,os,re,shutil,struct,subprocess,uuid
from pathlib import Path
import runtime,scx
from intel_experiment import read,save,sha,require,run_logged,MODEL_SHA
from hybrid import build,session
from hybrid.static import elf
from cdh import assets as common
from .policy import HERE,validate_source
RESERVE=common.RESERVE;RESULT_BUDGET=common.RESULT_BUDGET;INSTALL_BUDGET=common.INSTALL_BUDGET
BUILD_BUDGET=common.BUILD_BUDGET

def sources():
    return common.sources()|{str(p.relative_to(runtime.WORKSPACE)):sha(p)for p in HERE.rglob('*')if p.suffix in ['.py','.c','.h']}
def verify(stage,installed=False):
    m=common.verify(stage,installed,study='CHN',source_snapshot=sources)
    # An explicit existing source checkout avoids duplicating Frozen assets in a sparse worktree.
    # It is content/compiler/artifact checked by the unchanged official server contract.
    source=Path(m['source_checkout']).resolve(strict=True);runtime.SOURCE=source
    build.server_contract(Path(m['engine']))
    return m
def rule_text(root,rule,uid):return common.rule_text(root,rule,uid,policies='CHN')
def install(stage):return common.install(stage,verifier=verify,rule_factory=rule_text)
def disk_budget(stage,results):return common.disk_budget(stage,results)
def reseal_controller(stage):return common.reseal_controller(stage,verifier=verify,snapshot=sources)

def compile_extension(output,installation,engine,model):
    session.safe_boundary();inputs=sources();policy_sources=validate_source();h=build.verify_bundle(installation);build.server_contract(engine)
    require(sha(model)==MODEL_SHA,'Model differs');require(shutil.disk_usage(output.parent).free>=RESERVE+RESULT_BUDGET+INSTALL_BUDGET+BUILD_BUDGET,'624MiB build reserve required')
    output.mkdir(parents=True,mode=0o700,exist_ok=False);incdir=output/'include';incdir.mkdir()
    root=build.INSTALL_BASE/('chn-'+uuid.uuid4().hex);rule=common.SUDOERS/('llama-chn-'+root.name[4:])
    import argparse
    p=argparse.ArgumentParser();runtime.add_configuration(p);p.set_defaults(relaxed_host_checks=False,action='h-prepare')
    e=runtime.resolve(p.parse_args(['--resources','intel-hybrid-auto','--profile','unified-conservative','--policy','phase-fixed','--pool','roles','--transport','scalar']),h['engine']);e.update(parallel=1,scheduler='SCHED_EXT');session.validate_mode(e)
    plan=e['topology']['portable_plan'];tiers=[[c for c in t if c in e['cpus']]for t in plan['policy']['tiers']];require((e['threads'],e['batch_threads'],e['threads_http'])==(4,8,8)and list(map(len,tiers))==[4,4,0],'Reviewed P4+E4 4/8 resources differ')
    allowed=sorted(os.sched_getaffinity(0));house=sorted(set(allowed)&set(plan['snapshot']['online_cpus'])-set(e['cpus']));require(house,'No housekeeping CPU')
    (output/'topology.bin').write_bytes(struct.pack('<5I3072I',0x4e455741,1,*map(len,tiers),*[c for t in tiers for c in t+[0]*(1024-len(t))]))
    with (incdir/'vmlinux.h').open('x')as f:subprocess.run(['bpftool','btf','dump','file',str(scx.BTF),'format','c'],stdout=f,check=True,timeout=30)
    inc=['-I'+str(p)for p in [incdir,build.NATIVE,scx.CODE,scx.SCHEDULER_HEADERS]]+['-I/usr/include/'+subprocess.check_output(['cc','-dumpmachine'],text=True).strip()]
    run_logged(['clang','-target','bpf','-D__TARGET_ARCH_x86','-DNEW_A_DIAGNOSTICS','-g','-O2','-Wall','-Werror',*inc,'-c',str(HERE/'n.bpf.c'),'-o',str(output/'n.bpf.o')],output/'n-build.log',120)
    hs,hr=elf(installation/'h.bpf.o');ns,nr=elf(output/'n.bpf.o');changed='struct_ops/llama_stopping'
    sections=[s for s in hs if s.startswith(('struct_ops/','struct_ops.s/'))or s in ['uprobe','uretprobe']]
    require(all(hs[s]==ns[s]and hr.get(s)==nr.get(s)for s in sections if s!=changed),'Unexpected executable change outside stopping')
    from .static import compare_stopping
    delta=compare_stopping(hs[changed],hr[changed],ns[changed],nr[changed]);save(output/'static-delta.json',delta)
    require(hs['.struct_ops.link']==ns['.struct_ops.link'],'N struct_ops metadata differs')
    btf=subprocess.check_output(['bpftool','btf','dump','file',str(output/'n.bpf.o'),'format','raw'],text=True)
    ops=btf.split("STRUCT 'sched_ext_ops'",1)[1].split('\n[',1)[0];bits=int(re.search(r"'flags' type_id=\d+ bits_offset=(\d+)",ops)[1]);require(struct.unpack_from('<Q',ns['.struct_ops.link'],bits//8)[0]==8,'N must retain PARTIAL only')
    helper=incdir/'open-N';run_logged(['cc','-O2','-Wall','-Wextra','-Werror','-I'+str(build.NATIVE),str(build.HERE/'tests/open_object.c'),'-o',str(helper),'-lbpf'],output/'open-build.log',30)
    run_logged([str(helper),str(output/'n.bpf.o')],output/'open-check.log',30)
    held={str(installation/n):v for n,v in h['files'].items()};held[str(installation/'h-manifest.json')]=sha(installation/'h-manifest.json');held[str(root/'n.bpf.o')]=sha(output/'n.bpf.o')
    def header():
        (incdir/'engine-seal.h').write_text('#define H_SERVER_ELF '+json.dumps(str(installation/'engine/bin/llama-server'))+'\n#define H_MARKER_ELF '+json.dumps(str(installation/'engine/bin/libllama-server-impl.so'))+'\nstatic const struct {const char *path,*sha256;} h_engine_assets[]={'+','.join('{'+json.dumps(n)+','+json.dumps(v)+'}'for n,v in held.items())+'};\n')
    header();deps=runtime.SOURCE/'examples/gguf-hash/deps/sha256';cc=['cc','-std=gnu11','-O2','-g','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',*inc,'-I'+str(deps),'-I'+str(deps.parent)]
    run_logged([*cc,'-DNEW_A_DIAGNOSTICS','-DH_DECODE_ELF='+json.dumps(str(installation/'engine/bin'/(engine/'bin/libllama.so').resolve().name)),'-DBPF_OBJECT_PATH='+json.dumps(str(root/'n.bpf.o')),'-DRUNTIME_OBJECT_SHA256='+json.dumps(sha(output/'n.bpf.o')),'-DRUNTIME_POLICY="N"',str(build.NATIVE/'loader.c'),str(deps/'sha256.c'),'-o',str(output/'loader-N'),'-lbpf','-lelf','-lz'],output/'n-loader-build.log',120)
    held[str(root/'loader-N')]=sha(output/'loader-N');held[str(root/'topology.bin')]=sha(output/'topology.bin')
    bpftool=Path(shutil.which('bpftool')).resolve();held[str(bpftool)]=sha(bpftool);held[str(scx.BTF)]=sha(scx.BTF);held['/usr/bin/timeout']=sha(Path('/usr/bin/timeout'));header()
    (incdir/'fixed.h').write_text('\n'.join('#define '+k+' '+json.dumps(v)for k,v in {'CDH_ROOT':str(root),'CDH_RULE':str(rule),'CDH_SECOND_LOADER':str(root/'loader-N'),'CDH_POLICY_IDS':'CHN','CDH_H_LOADER':str(installation/'loader'),'CDH_BPFTOOL':str(bpftool),'CDH_KERNEL':os.uname().release,'CDH_BOOT_ID':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}.items())+f'\n#define CDH_UID {os.getuid()}\n#define CDH_HOUSEKEEPING {house[-1]}\nstatic const unsigned char cdh_selected[1024]={{'+','.join(str(int(c in e['cpus']))for c in range(1024))+'};\nstatic const unsigned char cdh_allowed[1024]={'+','.join(str(int(c in allowed))for c in range(1024))+'};\n')
    run_logged([*cc,str(common.HERE/'broker.c'),str(deps/'sha256.c'),'-o',str(output/'broker')],output/'broker-build.log',120)
    (output/'sudoers').write_text(rule_text(root,rule,os.getuid()));run_logged(['/usr/sbin/visudo','-cf',str(output/'sudoers')],output/'sudoers-check.log',30)
    files={n:sha(output/n)for n in ['n.bpf.o','loader-N','broker','topology.bin','sudoers']};(output/'FINAL_INPUTS.sha256').write_text(files['broker']+'\n'+files['sudoers']+'\n');files['FINAL_INPUTS.sha256']=sha(output/'FINAL_INPUTS.sha256')
    require(sources()==inputs,'Source changed during build')
    save(output/'manifest.json',dict(schema=1,policies='CHN',source_checkout=str(runtime.SOURCE.resolve()),candidate='H_STOPPING_CPU_READ_ELISION',kernel=os.uname().release,btf_sha256=sha(scx.BTF),install_root=str(root),rule=str(rule),uid=os.getuid(),allowed_cpus=allowed,files=files,sources=inputs,borrowed=held,h_installation=str(installation),h_manifest_sha256=sha(installation/'h-manifest.json'),engine=str(engine),model=str(model),model_sha256=MODEL_SHA,effective=e,host=session.host(e['cpus']),policy_sources=policy_sources,static_check=dict(status='STATIC_PASS_NOT_VERIFIER',N_programs=12,N_flags=8,unchanged_sections=[s for s in sections if s!=changed],delta=delta),native_inputs={str(p.relative_to(runtime.WORKSPACE)):sha(p)for p in [HERE/'assets.py',HERE/'policy.py',HERE/'static.py',HERE/'n.bpf.c',common.HERE/'assets.py',common.HERE/'broker.c']},verifier='NOT_RUN',attach='NOT_RUN',inference='NOT_RUN'))
    verify(output);return root
