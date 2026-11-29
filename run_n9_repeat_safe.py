#!/usr/bin/env python3
"""Run one explicitly selected n=9 repeat, preserving verified earlier records.
Requires the original run_experiments.py in the same directory. No security bypasses.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import run_experiments as core

SOURCE = {
    'Full': Path('reviewer3_results/20261128_221510_n9/n9_Full_rep01/run.json'),
    'FullLookup': Path('reviewer3_results/20261129_011434_n9/n9_FullLookup_rep01/run.json'),
    'Ordering': Path('reviewer3_results/20261129_011434_n9/n9_Ordering_rep01/run.json'),
}
MODES = ('Full', 'FullLookup', 'Ordering')
TARGET_SHA = 'f10a709469944c2183b4deb38878a89618164d11dcb4fa7e6ef21ba6ba2583e2'
ROOT = Path('reviewer3_results/n9_repeats_2_3').resolve()


def verify_record(path, mode, repeat, actual_sha):
    obj = json.loads(path.read_text(encoding='utf-8'))
    assert obj.get('n') == 9 and obj.get('mode') == mode and obj.get('repeat') == repeat, f'wrong n/mode/repeat: {path}'
    assert obj.get('status') == 'ok' and obj.get('exit_code') == 0, f'incomplete run: {path}'
    res = obj.get('results') or {}
    c = res.get('counters') or {}
    assert int(res.get('valid_tables', -1)) == 43903333, f'bad standings count: {path}'
    assert int(c.get('cNodes', -1)) == 566363679, f'bad DFS nodes: {path}'
    assert int(c.get('cBTCalls', -1)) == 138647550, f'bad exact calls: {path}'
    assert obj.get('checks') and all(v is True for v in obj['checks'].values()), f'failed checks: {path}'
    assert float(res.get('total_wall_seconds', 0)) > 0, f'bad duration: {path}'
    # The run metadata records the exact binary hash used to obtain each run.
    env_file = path.parent.parent / 'environment.json'
    assert env_file.is_file(), f'missing environment metadata: {env_file}'
    env = json.loads(env_file.read_text(encoding='utf-8'))
    assert env.get('exe_sha256','').lower() == actual_sha.lower(), f'executable mismatch: {path}'
    return obj


def baseline(root, sha):
    originals = {}
    for mode in MODES:
        src = SOURCE[mode]
        if not src.is_file():
            raise RuntimeError(f'Missing original verified n=9 run: {src}')
        originals[mode] = verify_record(src, mode, 1, sha)
    return originals


def records(root, sha, require_completed=False):
    original = baseline(root, sha)
    rows = []
    for mode in MODES:
        rows.append((original[mode],str(SOURCE[mode])))
        for repeat in (2, 3):
            candidate = root/f'n9_{mode}_rep{repeat:02d}'/'run.json'
            if candidate.exists():
                try:
                    obj=verify_record(candidate,mode,repeat,sha)
                    rows.append((obj,str(candidate)))
                except Exception:
                    if require_completed:
                        raise
            elif require_completed:
                raise RuntimeError(f'Missing verified repeat: {candidate}')
    return rows


def write_report(root, sha):
    run_rows = records(root,sha)
    cols=['n','mode','repeat','status','valid','app_total_wall_seconds','app_search_wall_seconds',
          'app_precompute_wall_seconds','app_total_cpu_seconds','outer_wall_seconds',
          'peak_working_set_sampled_gib','cNodes','cBTCalls','source_run_json']
    with (root/'N9_ALL_REPEATS.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=cols);writer.writeheader()
        for obj,src in run_rows:
            res=obj['results'];c=res['counters']
            writer.writerow({'n':9,'mode':obj['mode'],'repeat':obj['repeat'],'status':obj['status'],
              'valid':res['valid_tables'],'app_total_wall_seconds':res['total_wall_seconds'],
              'app_search_wall_seconds':res['wall_seconds'],
              'app_precompute_wall_seconds':res['precompute_wall_seconds'],
              'app_total_cpu_seconds':res['total_cpu_seconds'],
              'outer_wall_seconds':obj['outer_wall_seconds'],
              'peak_working_set_sampled_gib':obj['peak_working_set_sampled_gib'],
              'cNodes':c['cNodes'],'cBTCalls':c['cBTCalls'],'source_run_json':src})
    lines=['# Reviewer 3 | n=9 three-repeat comparison','',
       f'GHC 9.10.3 -O2 executable SHA-256: `{sha}`','',
       'App total = candidate search + lookup precomputation (when applicable).',
       'Only verified successful runs included. Rep 1 reused from earlier archives.','',
       '| Mode | Valid repeats | Mean app total (s) | Sample SD (s) | Mean precompute (s) |',
       '|---|---:|---:|---:|---:|']
    for mode in MODES:
        entries=[o['results'] for o,src in run_rows if o['mode']==mode]
        times=[float(r['total_wall_seconds']) for r in entries]
        pre=[float(r['precompute_wall_seconds']) for r in entries]
        sd = f'{statistics.stdev(times):.4f}' if len(times)>1 else 'n/a'
        lines.append(f'| {mode} | {len(times)} | {statistics.mean(times):.4f} | {sd} | {statistics.mean(pre):.4f} |')
    lines+=['','Full and Ordering may require lengthy runs. Do not interpret one run as a mean.',
            'Outer wall may include security prompt delays; use application times for primary comparisons.',
            'A successful run requires all machine-checked count and counter assertions.','']
    (root/'N9_ALL_REPEATS_REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    return run_rows


def safely_archive_incomplete(run_dir, root):
    if not run_dir.exists():return
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
    dst=root/'unsuccessful_attempts'/f'{run_dir.name}_{stamp}'
    dst.parent.mkdir(parents=True,exist_ok=True)
    k=1
    while dst.exists():
        dst=root/'unsuccessful_attempts'/f'{run_dir.name}_{stamp}_{k}'
        k+=1
    shutil.move(str(run_dir),str(dst))
    print(f'Archived previous incomplete attempt: {dst}',flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--exe',type=Path,required=True)
    ap.add_argument('--mode',choices=MODES)
    ap.add_argument('--repeat',type=int,choices=(2,3))
    ap.add_argument('--heap-gib',type=int,default=24)
    ap.add_argument('--max-ws-gib',type=float,default=32)
    ap.add_argument('--report-only',action='store_true')
    args=ap.parse_args()
    if not args.report_only and (not args.mode or not args.repeat):ap.error('--mode and --repeat are required')
    if not args.exe.is_file():ap.error('Executable not found')
    sha=core.sha256(args.exe)
    if sha.lower()!=TARGET_SHA:ap.error('EXE SHA256 differs from previous verified runs; refusing to mix binaries')
    ROOT.mkdir(parents=True,exist_ok=True)
    # One live benchmark manager at a time. Lock is released if it crashes.
    lock_handle=None
    try:
        if os.name=='nt':
            import msvcrt
            lock_handle=(ROOT/'.manager.lock').open('a+b')
            lock_handle.seek(0)
            try:msvcrt.locking(lock_handle.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError('Another n=9 manager is running; do not start parallel tests')
        initial=write_report(ROOT,sha)
        print(f'Previous verified successful records: {len(initial)} / 9',flush=True)
        if args.report_only:
            print('Report:',ROOT/'N9_ALL_REPEATS_REPORT.md');return 0
        folder=ROOT/f'n9_{args.mode}_rep{args.repeat:02d}'
        if folder.exists():
            try:
                verify_record(folder/'run.json',args.mode,args.repeat,sha)
                print('ALREADY COMPLETE — SKIPPED:',folder,flush=True)
                return 0
            except Exception:safely_archive_incomplete(folder,ROOT)
        if args.repeat==3:
            prior=ROOT/f'n9_{args.mode}_rep02'/'run.json'
            if not prior.exists():
                raise RuntimeError(f'Run repeat 2 for {args.mode} first; missing {prior}')
            verify_record(prior,args.mode,2,sha)
        # Older runner provides count checks, binary execution, RAM and timeout guards.
        args.profile='n9';args.max_hours=30;args.reserve_gib=8
        metadata=core.get_metadata(args.exe,args)
        (ROOT/'environment.json').write_text(json.dumps(metadata,indent=2,default=str),encoding='utf-8')
        print(f'START n=9 {args.mode} repeat {args.repeat}/3 (no other algorithm will start automatically)',flush=True)
        try:
            core.run_case(args.exe,ROOT,9,args.mode,args.repeat,args)
        except Exception:
            write_report(ROOT,sha)
            raise
        complete=write_report(ROOT,sha)
        print(f'SUCCESS. Verified runs: {len(complete)} / 9; report: {ROOT / "N9_ALL_REPEATS_REPORT.md"}',flush=True)
        return 0
    except Exception as e:
        print('STOPPED:',e,file=sys.stderr)
        return 4
    finally:
        if lock_handle is not None:
            try:lock_handle.close()
            except Exception:pass

if __name__=='__main__':raise SystemExit(main())
