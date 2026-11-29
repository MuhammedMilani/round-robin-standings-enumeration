#!/usr/bin/env python3
"""Reviewer 3 reproducible Haskell benchmark runner; Python stdlib only.
No security policy changes, executable renaming, or bypass functionality.
"""
import argparse, csv, ctypes, hashlib, json, os, platform, re, shutil, statistics, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

EXPECTED = {1:1, 2:2, 3:7, 4:40, 5:367, 6:4828, 7:82788, 8:1750152, 9:43903333}
FULL_NODES = {2:5,3:27,4:237,5:2958,6:47403,7:926136,8:21333727,9:566363679}
FULL_BT = {2:2,3:10,4:74,5:847,6:12803,7:239960,8:5354863,9:138647550}
PROFILES = {
    'smoke': [(n,m) for n in range(2,6) for m in ('Full','FullLookup','Ordering')],
    'compare7': [(7,m) for m in ('Full','FullLookup','Ordering')],
    'compare8': [(8,m) for m in ('Full','FullLookup','Ordering')],
    'n9': [(9,m) for m in ('Full','FullLookup','Ordering')],
    'gc8': [(8,m) for m in ('Full','FullLookup')],
}


def gib(x): return round(x/1024**3, 3) if x is not None else None

def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def windows_memory_available():
    if os.name != 'nt': return None
    from ctypes import wintypes
    class MemoryStatus(ctypes.Structure):
        _fields_=[('dwLength',wintypes.DWORD),('dwMemoryLoad',wintypes.DWORD),
                  ('ullTotalPhys',ctypes.c_ulonglong),('ullAvailPhys',ctypes.c_ulonglong),
                  ('ullTotalPageFile',ctypes.c_ulonglong),('ullAvailPageFile',ctypes.c_ulonglong),
                  ('ullTotalVirtual',ctypes.c_ulonglong),('ullAvailVirtual',ctypes.c_ulonglong),
                  ('ullAvailExtendedVirtual',ctypes.c_ulonglong)]
    x=MemoryStatus();x.dwLength=ctypes.sizeof(x)
    return x.ullAvailPhys if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(x)) else None

def windows_working_set(proc):
    if os.name!='nt': return None
    from ctypes import wintypes
    class Pmc(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)] + [(n,ctypes.c_size_t) for n in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage','PrivateUsage')]
    x=Pmc();x.cb=ctypes.sizeof(x)
    try:
        if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(proc._handle)),ctypes.byref(x),x.cb):return x.WorkingSetSize
    except Exception:pass
    return None

def get_metadata(exe,args):
    info={'created_at_utc':datetime.now(timezone.utc).isoformat(), 'platform':platform.platform(),
          'python':sys.version.split()[0],'cpu':platform.processor(), 'physical_memory_available_start_gib':gib(windows_memory_available()),
          'exe':str(exe.resolve()),'exe_sha256':sha256(exe),'arguments':vars(args)}
    if os.name=='nt':
        try:
            p=subprocess.run(['powershell','-NoProfile','-Command',
              '$c=Get-CimInstance Win32_Processor|Select-Object -First 1;'
              '$o=Get-CimInstance Win32_OperatingSystem;'
              '[pscustomobject]@{CPU=$c.Name;Cores=$c.NumberOfCores;Logical=$c.NumberOfLogicalProcessors;RAMGiB=[math]::Round($o.TotalVisibleMemorySize/1MB,2)}|ConvertTo-Json -Compress'],
              capture_output=True,text=True,timeout=20)
            if p.returncode==0:info['windows_hardware']=json.loads(p.stdout)
        except Exception:pass
    return info

def ensure_launch(exe):
    # A successful launch is required before ANY durations are recorded.
    try:
        p=subprocess.run([str(exe),'--help'],capture_output=True,text=True,timeout=60)
    except (OSError,subprocess.TimeoutExpired) as e:
        raise RuntimeError('PROGRAM COULD NOT START. Windows may block locally compiled executables. '
                           'Do not disable institutional security controls. Obtain authorized approval or run on a permitted machine. '
                           'Underlying error: '+str(e)) from e
    if p.returncode!=0 or 'Usage:' not in p.stdout:
        raise RuntimeError('Program --help check failed: '+(p.stdout+' '+p.stderr)[-800:])

def run_case(exe,root,n,mode,rep,args):
    run=root/f'n{n}_{mode}_rep{rep:02d}'
    run.mkdir(parents=True,exist_ok=False)
    cmd=[str(exe),'--n',str(n),'--mode',mode,'--out',str(run/'haskell'),'+RTS',f'-M{args.heap_gib}G']
    if args.profile=='gc8':cmd+=['-s']
    cmd+=['-RTS']
    data={'n':n,'mode':mode,'repeat':rep,'command':cmd,'status':'starting',
          'started_utc':datetime.now(timezone.utc).isoformat()}
    (run/'command.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
    free=windows_memory_available()
    if free is not None and free < (args.max_ws_gib+args.reserve_gib)*1024**3:
        raise RuntimeError(f'Not enough available RAM: {gib(free)} GiB; '
                           f'need at least {args.max_ws_gib+args.reserve_gib} GiB. Lower limits only if justified.')
    print(f'  START n={n} {mode} repeat={rep}; available RAM={gib(free)} GiB',flush=True)
    with (run/'stdout.txt').open('wb') as sout, (run/'stderr.txt').open('wb') as serr:
        t0=time.perf_counter()
        try: proc=subprocess.Popen(cmd,stdout=sout,stderr=serr,cwd=str(root.parent))
        except OSError as e:
            data.update(status='launch_denied',error=str(e))
            (run/'run.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
            raise RuntimeError('Execution denied; no time measurement is valid. Check approved security logs. '+str(e)) from e
        peak=0
        reason=''
        while proc.poll() is None:
            mem=windows_working_set(proc)
            if mem is not None:peak=max(peak,mem)
            if mem is not None and mem>args.max_ws_gib*1024**3:
                reason=f'Working-set limit exceeded: {gib(mem)} GiB';proc.kill();break
            if time.perf_counter()-t0>args.max_hours*3600:
                reason='Time limit exceeded';proc.kill();break
            time.sleep(1)
        rc=proc.wait();elapsed=time.perf_counter()-t0
    stdout=(run/'stdout.txt').read_text(errors='replace')
    stderr=(run/'stderr.txt').read_text(errors='replace')
    data.update(status='failed',exit_code=rc,outer_wall_seconds=elapsed,
                peak_working_set_sampled_gib=gib(peak) if peak else None,
                ended_utc=datetime.now(timezone.utc).isoformat())
    if reason: data['error']=reason
    if rc==0 and not reason:
        f=run/'haskell'/f'result_{n}_{mode}.json'
        try:
            res=json.loads(f.read_text(encoding='utf-8'))
            observed=int(res['valid_tables']); c=res['counters']
            checks={'count_matches_expected':observed==EXPECTED[n],
                    'true_tests_equal_count':int(c['cBTTrue'])==observed,
                    'tested_eq_succeeded_plus_failed':int(c['cBTCalls'])==int(c['cBTTrue'])+int(c['cBTFalse']),
                    'stdout_count_matches': bool(re.search(r'Valid count:\s*'+str(observed)+r'\b',stdout))}
            if mode in ('Full','FullLookup'):
                checks['full_dfs_nodes_match']=int(c['cNodes'])==FULL_NODES[n]
                checks['full_leaf_tests_match']=int(c['cBTCalls'])==FULL_BT[n]
            if mode=='FullLookup':checks['lookup_precompute_count']=int(res['precompute_standing_count'])==EXPECTED[n-1]
            data.update(results=res,checks=checks,status='ok' if all(checks.values()) else 'invalid')
        except Exception as e:data['error']='Output verification error: '+str(e)
    else:data['error']=data.get('error') or stderr[-1200:] or f'exit code {rc}'
    (run/'run.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
    print(f'  END {data["status"]}: {elapsed:.2f}s outer; '+str(data.get('error','')),flush=True)
    if data['status']!='ok':raise RuntimeError(f'Run failed or verification failed; see {run / "run.json"}')
    return data

def report(root,results,metadata):
    fields=['n','mode','repeat','valid','outer_wall_seconds','app_search_wall_seconds','app_precompute_wall_seconds','app_total_wall_seconds','app_total_cpu_seconds','peak_working_set_sampled_gib','cNodes','cBTCalls','cBTFalse','cBTTrue','cPrOrder','cPrPart','cPrGlobal','cBoundExcluded','status']
    rows=[]
    for d in results:
        r=d['results'];c=r['counters']
        rows.append({'n':d['n'],'mode':d['mode'],'repeat':d['repeat'],'valid':r['valid_tables'],
            'outer_wall_seconds':d['outer_wall_seconds'],'app_search_wall_seconds':r['wall_seconds'],
            'app_precompute_wall_seconds':r['precompute_wall_seconds'],'app_total_wall_seconds':r['total_wall_seconds'],
            'app_total_cpu_seconds':r['total_cpu_seconds'],
            'peak_working_set_sampled_gib':d['peak_working_set_sampled_gib'],
            **{k:c[k] for k in fields if k.startswith('c')},'status':d['status']})
    with (root/'runs.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    lines=['# Reviewer 3 — measured results','',f'Host: `{metadata.get("windows_hardware",metadata.get("cpu"))}`',
           f'Executable SHA-256: `{metadata["exe_sha256"]}`','',
           'Timing definitions: app search excludes S_(n-1) construction; app total includes it; outer wall includes process startup, serialization, and exit.','',
           '| n | Mode | Runs | Mean total wall (s) | SD total wall (s) | Mean search (s) | Mean precompute (s) |',
           '|---:|---|---:|---:|---:|---:|---:|']
    for k in sorted(set((r['n'],r['mode']) for r in rows)):
        a=[r for r in rows if (r['n'],r['mode'])==k];v=[float(x['app_total_wall_seconds']) for x in a]
        fmt=lambda x:f'{x:.4f}'
        lines.append(f'| {k[0]} | {k[1]} | {len(a)} | {fmt(statistics.mean(v))} | {fmt(statistics.stdev(v)) if len(v)>1 else "n/a"} | '
                     f'{fmt(statistics.mean(x["app_search_wall_seconds"] for x in a))} | {fmt(statistics.mean(x["app_precompute_wall_seconds"] for x in a))} |')
    lines+=['','All rows passed count and counter checks; see runs.csv and each run.json for evidence.',
            'DO NOT merge timings from a different computer/compiler into this table.',
            'Do not interpret BT calls as the number of Search calls that failed: here cBTCalls counts exact leaf-test invocations.',
            'FullLookup has additional S_(n-1) memory and precomputation costs.',
            'A compiled executable is not included; compile source on an authorized machine.']
    (root/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe',type=Path,required=True,help='Path to approved, built rrenumlookup executable')
    p.add_argument('--profile',choices=PROFILES,default='smoke')
    p.add_argument('--repeats',type=int,default=None)
    p.add_argument('--heap-gib',type=int,default=24)
    p.add_argument('--max-ws-gib',type=float,default=32)
    p.add_argument('--reserve-gib',type=float,default=8)
    p.add_argument('--max-hours',type=float,default=30)
    p.add_argument('--results-root',type=Path,default=Path('reviewer3_results'))
    args=p.parse_args()
    if not args.exe.is_file():p.error('exe not found: '+str(args.exe))
    if args.repeats is None:args.repeats={'smoke':1,'compare7':3,'compare8':3,'n9':1,'gc8':1}[args.profile]
    if args.repeats<1 or args.repeats>10:p.error('repeats must be 1 to 10')
    if args.heap_gib>=args.max_ws_gib:print('WARNING: heap ceiling and process WS are different quantities; size them with headroom.',file=sys.stderr)
    root=args.results_root.resolve()/f'{datetime.now().strftime("%Y%m%d_%H%M%S")}_{args.profile}'
    root.mkdir(parents=True,exist_ok=False)
    metadata=get_metadata(args.exe,args)
    (root/'environment.json').write_text(json.dumps(metadata,indent=2,default=str),encoding='utf-8')
    print('RESULTS:',root,flush=True)
    try:ensure_launch(args.exe)
    except Exception as e:
        (root/'PREFLIGHT_ERROR.txt').write_text(str(e)+'\n',encoding='utf-8')
        print('PREFLIGHT FAILED:',e,file=sys.stderr);return 2
    if args.profile=='smoke':
        try:
            z=subprocess.run([str(args.exe),'--self-test'],capture_output=True,text=True,timeout=180)
            (root/'self_test.txt').write_text(z.stdout+'\n'+z.stderr,encoding='utf-8')
            if z.returncode!=0 or 'All self-tests passed.' not in z.stdout:raise RuntimeError('self-test failed; see self_test.txt')
        except Exception as e:print('SELF-TEST FAILED:',e,file=sys.stderr);return 3
    results=[]
    # Interleave algorithms across rounds to mitigate temporal drift.
    cases=PROFILES[args.profile]
    for repeat in range(1,args.repeats+1):
        for n,mode in (cases if repeat%2 else list(reversed(cases))):
            try:
                result=run_case(args.exe,root,n,mode,repeat,args);results.append(result)
                report(root,results,metadata)
            except Exception as e:
                (root/'LAST_ERROR.txt').write_text(str(e)+'\n',encoding='utf-8')
                print('STOPPED:',e,file=sys.stderr);return 4
    print('SUCCESS: all runs completed and verified. Report:',root/'REPORT.md')
    return 0
if __name__=='__main__':raise SystemExit(main())
