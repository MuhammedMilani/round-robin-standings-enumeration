#!/usr/bin/env python3
"""Safe, resumable n=2..6 comparisons on the same verified executable.
Uses the original run_experiments.py for execution and validity checks.
Does not alter older result folders or security configuration.
"""
import argparse,csv,json,os,shutil,statistics,sys
from datetime import datetime
from pathlib import Path
import run_experiments as core

SHA='f10a709469944c2183b4deb38878a89618164d11dcb4fa7e6ef21ba6ba2583e2'
MODES=('Full','FullLookup','Ordering')
ROOT=Path('reviewer3_results/n2_to_n6_three_repeats').resolve()

def verified(p,n,mode,rep):
    d=json.loads(p.read_text(encoding='utf-8'))
    r=d.get('results') or {}; c=r.get('counters') or {}; checks=d.get('checks') or {}
    assert (d.get('n'),d.get('mode'),d.get('repeat'))==(n,mode,rep)
    assert d.get('status')=='ok' and d.get('exit_code')==0
    assert checks and all(v is True for v in checks.values())
    assert int(r['valid_tables'])==core.EXPECTED[n]
    assert int(c['cBTCalls'])==int(c['cBTTrue'])+int(c['cBTFalse'])
    assert float(r['total_wall_seconds'])>=0
    return d

def archive_incomplete(run):
    dest=ROOT/'unsuccessful_attempts'/f'{run.name}_{datetime.now():%Y%m%d_%H%M%S}'
    dest.parent.mkdir(exist_ok=True,parents=True)
    k=1
    while dest.exists():
        dest=dest.with_name(dest.name+f'_{k}');k+=1
    shutil.move(str(run),str(dest))
    print('Archived incomplete run:',dest,flush=True)

def report(exe_sha):
    rows=[]
    for n in range(2,7):
        for mode in MODES:
            for rep in range(1,4):
                p=ROOT/f'n{n}_{mode}_rep{rep:02d}'/'run.json'
                if not p.exists(): continue
                try:d=verified(p,n,mode,rep)
                except Exception:continue
                r=d['results'];c=r['counters']
                rows.append({'n':n,'mode':mode,'repeat':rep,'valid':r['valid_tables'],
                  'app_total_wall_seconds':r['total_wall_seconds'],
                  'app_search_wall_seconds':r['wall_seconds'],
                  'app_precompute_wall_seconds':r['precompute_wall_seconds'],
                  'app_total_cpu_seconds':r['total_cpu_seconds'],
                  'outer_wall_seconds':d['outer_wall_seconds'],
                  'cNodes':c['cNodes'],'cBTCalls':c['cBTCalls'],'cPrOrder':c['cPrOrder'],
                  'cPrPart':c['cPrPart'],'source_run_json':str(p)})
    fields=['n','mode','repeat','valid','app_total_wall_seconds','app_search_wall_seconds',
      'app_precompute_wall_seconds','app_total_cpu_seconds','outer_wall_seconds',
      'cNodes','cBTCalls','cPrOrder','cPrPart','source_run_json']
    with (ROOT/'N2_N6_VERIFIED_RUNS.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    lines=['# n=2..6 | three-repeat verification','',f'Executable SHA256: `{exe_sha}`',
      '',f'Verified successful runs: {len(rows)} / 45','',
      'App total includes lookup precompute; durations for tiny n may be below timer resolution.',
      '', '| n | mode | runs | mean app total seconds | sample SD seconds | mean precompute seconds |',
      '|---:|---|---:|---:|---:|---:|']
    for n in range(2,7):
        for mode in MODES:
            rr=[r for r in rows if r['n']==n and r['mode']==mode]
            if not rr: continue
            v=[float(r['app_total_wall_seconds']) for r in rr]
            pre=[float(r['app_precompute_wall_seconds']) for r in rr]
            sd=f'{statistics.stdev(v):.8f}' if len(v)>1 else 'n/a'
            lines.append(f'| {n} | {mode} | {len(v)} | {statistics.mean(v):.8f} | {sd} | {statistics.mean(pre):.8f} |')
    (ROOT/'N2_N6_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return rows

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--exe',type=Path,required=True)
    a.add_argument('--n',type=int,choices=range(2,7),required=True)
    a.add_argument('--heap-gib',type=int,default=8)
    a.add_argument('--max-ws-gib',type=float,default=8)
    a.add_argument('--reserve-gib',type=float,default=4)
    args=a.parse_args()
    args.profile='smoke';args.max_hours=2
    if not args.exe.is_file():a.error('EXE missing')
    sha=core.sha256(args.exe)
    if sha.lower()!=SHA:a.error('EXE hash mismatch. Do not mix builds.')
    ROOT.mkdir(exist_ok=True,parents=True)
    # Sequential manager lock, avoiding concurrent benchmarks.
    lock=None
    try:
        if os.name=='nt':
            import msvcrt
            lock=(ROOT/'.manager.lock').open('a+b');lock.seek(0)
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError('Another benchmark manager running')
        envpath=ROOT/'environment.json'
        if envpath.exists():
            env=json.loads(envpath.read_text(encoding='utf-8'))
            if env.get('exe_sha256','').lower()!=sha.lower():raise RuntimeError('environment executable hash mismatch')
        else:envpath.write_text(json.dumps(core.get_metadata(args.exe,args),indent=2,default=str),encoding='utf-8')
        print(f'START small-n experiment n={args.n}, modes={MODES}, 3 runs each',flush=True)
        for rep in (1,2,3):
            seq=MODES if rep%2 else tuple(reversed(MODES))
            for mode in seq:
                run=ROOT/f'n{args.n}_{mode}_rep{rep:02d}'
                if run.exists():
                    try:
                        verified(run/'run.json',args.n,mode,rep)
                        print(f'SKIPPED verified n={args.n} {mode} rep={rep}',flush=True)
                        continue
                    except Exception:archive_incomplete(run)
                core.run_case(args.exe,ROOT,args.n,mode,rep,args)
                report(sha)
        rows=report(sha)
        thisn=sum(r['n']==args.n for r in rows)
        print(f'SUCCESS n={args.n}: {thisn}/9 verified; global {len(rows)}/45',flush=True)
        print('Report:',ROOT/'N2_N6_REPORT.md',flush=True)
        return 0
    except Exception as e:
        report(sha)
        print('STOPPED:',e,file=sys.stderr)
        return 4
    finally:
        if lock:lock.close()
if __name__=='__main__':raise SystemExit(main())
