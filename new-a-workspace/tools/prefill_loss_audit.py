#!/usr/bin/env python3
"""Saved-evidence audit only. No session, inference, sudo or BPF entrypoint."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def normalized_server(argv):
    """Only documented wrapper/socket/ephemeral port are policy-specific."""
    n = next(i for i, v in enumerate(argv) if Path(v).name == 'llama-server')
    require(argv[:3] == ['taskset', '-c', '0,2,4,6,8,9,10,11'], 'CPU argv differs')
    result = argv[n:]
    require(result.count('--port') == 1, 'Missing/duplicate port')
    result[result.index('--port') + 1] = 'EPHEMERAL_PORT'
    return result


def workers_summary(rows, cpus, policy):
    require(rows and all(r['affinity'] == cpus and r['policy'] == policy for r in rows),
            'Saved worker affinity/policy mismatch')
    return dict(count=len(rows), policy=policy, cpus=cpus,
                nice='NOT_RECORDED', roles='NOT_VERIFIED_OPENMP_ROLES')


def host_summary(rows, expected):
    require(rows and all(r['settings'] == expected for r in rows), 'Host settings mismatch')
    temperatures = [v for r in rows for v in r['temperature_c'].values()]
    require(temperatures and max(temperatures) <= 70, 'Temperature contract failed')
    counters = set(rows[0]['throttle'])
    require(all(set(r['throttle']) == counters for r in rows), 'Throttle fields differ')
    changes = {k: int(rows[-1]['throttle'][k]) - int(rows[0]['throttle'][k]) for k in counters}
    require(not any(changes.values()), 'Stored throttle increment/decrement')
    frequency = {str(cpu): [int(r['frequency_khz'][str(cpu)]) for r in rows
                           if r['frequency_khz'].get(str(cpu)) is not None]
                 for cpu in expected['cpufreq']}
    return dict(samples=len(rows), temperature_min_c=min(temperatures),
                temperature_max_c=max(temperatures), throttle_changes=changes,
                frequency_khz={cpu: dict(min=min(v), max=max(v), mean=statistics.mean(v))
                               for cpu, v in frequency.items() if v},
                scope='Whole server lifetime coarse samples; not phase-resolved or residency-weighted')


def output_new(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def audit(args):
    ref = args.reference.resolve(strict=True)
    root = args.campaign.resolve(strict=True)
    output = args.output.resolve()
    require(not output.exists(), 'Preserve existing audit; use a new output path')
    require(not output.is_relative_to(root), 'Never write inside original campaign')
    require(not output.is_relative_to(ref) and not output.is_relative_to(args.n.resolve()),
            'Never write inside preserved H or N assets')
    c = read(root / 'protocol.json')
    require(Path(c['worktree']) == ref, 'Wrong actual reference worktree')
    head = subprocess.check_output(['git', '-C', str(ref), 'rev-parse', 'HEAD'], text=True).strip()
    require(head == c['head'], 'Reference HEAD differs from sealed campaign')
    require(subprocess.check_output(['git', '-C', str(ref), 'branch', '--show-current'],
                                     text=True).strip() == c['branch'], 'Reference branch differs')
    require(not subprocess.check_output(['git', '-C', str(ref), 'status', '--porcelain',
                                         '--untracked-files=no'], text=True).strip(), 'Reference dirty')
    sys.path.insert(0, str(ref / 'new-a-workspace/tools/integration_v2'))
    import runtime
    from cdh import campaign, analysis
    from hybrid import build
    from hybrid.static import elf
    require(digest(root / 'protocol.json') == read(root / 'protocol.sha256.json')['sha256'],
            'Campaign seal differs')
    before = campaign.tree(root)
    state = read(root / 'ledger.json')
    require(len(c['schedule']) == len(state['successes']) == len(state['attempts']) == 24,
            'Expected 6 functional and 18 performance sessions')
    require(all(len(v) == 1 for v in state['attempts'].values()), 'Unexpected retry')
    m = read(Path(c['stage']) / 'manifest.json')
    require(digest(Path(c['stage']) / 'manifest.json') == c['manifest_sha256'], 'Stage seal differs')
    bundle = Path(m['h_installation'])
    hm = build.verify_bundle(bundle)  # read-only current artifact/source/hash validation
    require(digest(Path(c['model'])) == m['model_sha256'], 'Current model differs from contract')
    fixture = build.HERE / 'frozen-request.json'
    require(digest(fixture) == c['workload']['fixture_sha256'], 'Current fixture differs')
    payload = read(fixture)
    expected_env = runtime.environment(type('Options', (), dict(state_log=False, worker_log=False))(),
                                       c['effective'], bundle / 'engine')
    env_values = {k: v for k, v in expected_env.items() if k.startswith(('OMP_', 'GGML_', 'NEWA_'))}
    rows, visits, all_contents, prompts, settings, argvs, library_sets = [], [], set(), set(), set(), [], []
    stats_rows = []
    for v in c['schedule']:
        attempt = Path(state['successes'][v['id']])
        raw = campaign.revalidate(attempt, c, v)  # official saved raw validator, no run/check/load
        cp = attempt / 'checkpoint'
        conf = read(cp / 'checkpoint.json')
        require(conf['manifest_sha256'] == m['h_manifest_sha256'], 'Different H/server receipt')
        require(conf['model_sha256'] == m['model_sha256'], 'Different saved model identity')
        command = read(cp / 'server-command.json')
        argvs.append(normalized_server(command['argv']))
        require(command['env_keys'] == sorted([*expected_env, 'LLAMA_API_KEY']), 'Environment keys differ')
        worker_rows = {}
        for role in ['workers-start', 'warmup-1-workers', 'warmup-2-workers', 'measured-workers']:
            worker_rows[role] = workers_summary(read(cp / (role + '.json')), conf['effective']['cpus'],
                                                0 if v['policy'] == 'C' else 7)
        for role in ['warmup-1', 'warmup-2', 'measured']:
            r = read(cp / (role + '-response.json'))
            all_contents.add(hashlib.sha256(r['content'].encode()).hexdigest())
            prompts.add(hashlib.sha256(r['prompt'].encode()).hexdigest())
            settings.add(json.dumps(r['generation_settings'], sort_keys=True))
            require(r['prompt'] == '<｜begin▁of▁sentence｜>' + payload['prompt'], 'Saved input differs')
            libs = read(cp / (role + '-libraries.json'))['loaded_libraries']
            library_sets.append([(x['path'], x['sha256']) for x in libs])
        hosts = [json.loads(line) for line in (cp / 'host-samples.jsonl').read_text().splitlines()]
        response = read(cp / 'measured-response.json')
        item = dict(visit=v['id'], stage=v['stage'], policy=v['policy'], block=v['block'],
                    position=v['position'], workers=worker_rows,
                    host=host_summary(hosts, c['host']['settings']),
                    loader_and_supervisor=read(attempt / 'supervisor-result.json')['exit_codes'],
                    response_tokens=[response['timings'][k] for k in ['prompt_n', 'predicted_n', 'cache_n']],
                    server_trace_present='compute_profile_trace start:' in (cp / 'server.log').read_text(),
                    pool_log=[line for line in (cp / 'server.log').read_text().splitlines()
                              if line.startswith('NEWA_INTEGRATION_V2 ')])
        if v['policy'] != 'C':
            s = read(cp / 'scheduler-stats.json')
            lifetime = dict(visit=v['id'], policy=v['policy'], scope='Loader lifetime; includes startup/warmups',
                            selected=[sum(r['selected'][i] for r in s['cpus']) for i in range(4)],
                            **{k: sum(r[k] for r in s['cpus']) for k in
                               ['running', 'stopping', 'runtime_ns', 'migrations', 'events_attempted',
                                'events_dropped', 'mask_violations', 'tracking_failures']})
            lifetime['callback_CPU_is_not_selected_CPU'] = True
            if v['policy'] == 'H':
                lifetime['choices'] = {k: sum(r[k] for r in s['hybrid_choices']) for k in
                                      ['prefill_x_attempts', 'prefill_x_successes', 'decode_x_attempts', 'inactive_x_attempts']}
                lifetime['control'] = {k: s['hybrid_control'][k] for k in
                                       ['generation', 'arms', 'disarms', 'stops', 'prefill_enters', 'prefill_returns',
                                        'decode_enters', 'decode_returns', 'error_count', 'gate', 'call_depth']}
            stats_rows.append(lifetime)
        visits.append(item)
        if v['stage'] == 'PERFORMANCE':
            rows.append(dict(block=v['block'], position=v['position'], policy=v['policy'],
                             **{k: raw['rows'][-1][k] for k in analysis.METRICS}))
    require(all(x == argvs[0] for x in argvs), 'Common server args mismatch')
    require(all(x == library_sets[0] for x in library_sets), 'Mapped library set/hash mismatch')
    require(len(all_contents) == len(prompts) == len(settings) == 1, 'Output/prompt/sampling mismatch')
    computed = analysis.analyze(rows)
    require(computed == read(args.analysis), 'Saved and recomputed complete analysis differ')
    static = {}
    for p, obj in [('D', Path(c['stage']) / 'd.bpf.o'), ('H', bundle / 'h.bpf.o')]:
        sections, relocs = elf(obj)
        static[p] = dict(sha256=digest(obj), sections={n: len(b) // 8 for n, b in sections.items()
                        if n.startswith(('struct_ops/', 'struct_ops.s/')) or n in ['uprobe', 'uretprobe']})
    nroot = args.n.resolve(strict=True)
    require(subprocess.check_output(['git', '-C', str(nroot / 'worktree'), 'rev-parse', 'HEAD'],
                                     text=True).strip() == 'b7b8cdeb9a7a3254cb06cb715b6d1f6880142112',
            'N source HEAD changed')
    n_receipt = read(nroot / 'native/manifest.json')
    require(digest(nroot / 'native/n.bpf.o') == n_receipt['files']['n.bpf.o'], 'N object changed')
    prior = c.get('supersedes')
    require(not prior or campaign.tree(Path(prior['protocol']).parent) == prior['files'], 'Prior failure raw changed')
    backgrounds = [read(p) for p in root.glob('background-observation-*.json')]
    require(before == campaign.tree(root), 'Audit mutated original raw')
    result = dict(status='SAVED_ONLY_AUDIT_PASS_CAUSE_UNRESOLVED', reference_head=head,
                  protocol_sha256=digest(root / 'protocol.json'), official_revalidated_sessions=24,
                  performance_samples=18, historical_samples_included=0, analysis=computed,
                  conditions=dict(common_server_argv=argvs[0], library_identity=library_sets[0],
                                  environment_values_from_source_not_snapshot=env_values,
                                  output_sha256=sorted(all_contents), prompt_sha256=sorted(prompts),
                                  fixture_sha256=digest(fixture),
                                  reconstructed_HTTP_body_sha256=hashlib.sha256(json.dumps(payload).encode('ascii')).hexdigest(),
                                  wire_bytes='NOT_CAPTURED_SOURCE_RECONSTRUCTED',
                                  historical_system_library_hashes='NOT_RECORDED',
                                  nice_cgroup_and_per_thread_priority='NOT_RECORDED'),
                  server_asset_sha256=hm['files']['engine/bin/llama-server'], model_sha256=m['model_sha256'],
                  visits=visits, lifetime_statistics=stats_rows, static=static,
                  N=dict(head='b7b8cdeb9a7a3254cb06cb715b6d1f6880142112',
                         policy='H_STOPPING_CPU_READ_ELISION', static=n_receipt['static_check'],
                         performance='NOT_RUN_NO_PERFORMANCE_CONCLUSION'),
                  background=dict(records=len(backgrounds), apps_records=sum(bool(x['apps']) for x in backgrounds),
                                  observed_names=sorted({a['comm'] for x in backgrounds for a in x['apps']}),
                                  attribution='No per-request time/CPU utilization of apps recorded'),
                  prior_failure={k: v for k, v in (prior or {}).items() if k != 'files'},
                  no_new_inference=True, no_sudo_or_kernel_actions=True,
                  strict_acceptance='FAILED', safety_verdict='FAIL', overhead_review='REQUIRED',
                  disk=dict(actual_free_bytes=shutil.disk_usage(output.parent).free, reserve_bytes=536870912,
                            prior_campaign_run_requirement_bytes=620756992,
                            live_diagnostic_requirement_bytes='NOT_FINALIZED_NO_EXECUTABLE_COLLECTOR'))
    outputs = {'inputs.sha256.json': before, 'audit.json': result,
               'immutability.json': dict(original_tree_unchanged=True, files=len(before))}
    encoded_bytes = sum(len((json.dumps(v, ensure_ascii=False, indent=2) + '\n').encode())
                        for v in outputs.values())
    require(encoded_bytes <= 8388608, 'Saved audit exceeds its 8MiB output budget')
    require(shutil.disk_usage(output.parent).free > encoded_bytes, 'Not enough space for saved audit')
    output.mkdir(parents=True)
    for name, value in outputs.items():
        output_new(output / name, value)
    print(json.dumps(dict(status=result['status'], sessions=24, samples=18, output=str(output))))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['reference', 'campaign', 'analysis', 'n', 'output']:
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    # Imports and official saved validators may read proc/config; no privileged or server programs allowed.
    def guard(event, data):
        if event == 'subprocess.Popen':
            argv = list(data[1])
            require(Path(str(data[0])).name == 'git' and
                    any(v in argv for v in ['rev-parse', 'status', 'branch']), 'Read-only audit subprocess denied')
    sys.addaudithook(guard)
    audit(a)


if __name__ == '__main__':
    main()
