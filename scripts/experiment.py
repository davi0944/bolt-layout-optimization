import argparse,hashlib,json,os,platform,random,statistics,struct,subprocess,time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workloads'))
from generate import generate

def run(cmd,log=None):
    p=subprocess.run([str(x) for x in cmd],text=True,capture_output=True,timeout=180)
    if log:Path(log).write_text(p.stdout+p.stderr)
    if p.returncode:
        raise RuntimeError(f'{cmd} exited {p.returncode}: {p.stdout}\n{p.stderr}')
    return p.stdout

def text_hash(binary,out):
    # objcopy rewrites its input when no output ELF is supplied. Read directly:
    # post-BOLT ELF program headers must remain exactly as emitted by BOLT.
    data=Path(binary).read_bytes()
    assert data[:6]==b'\x7fELF\x02\x01'
    header=struct.unpack_from('<16sHHIQQQIHHHHHH',data)
    sections=[struct.unpack_from('<IIQQQQIIQQ',data,header[6]+i*header[11]) for i in range(header[12])]
    names_section=sections[header[13]]
    names=data[names_section[4]:names_section[4]+names_section[5]]
    for section in sections:
        if names[section[0]:].split(b'\0',1)[0]==b'.text':
            content=data[section[4]:section[4]+section[5]]
            Path(out).write_bytes(content)
            return hashlib.sha256(content).hexdigest()
    raise AssertionError('Missing .text')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',default='results');ap.add_argument('--functions',type=int,default=128);a=ap.parse_args()
    if not 1 <= a.functions <= 256:raise ValueError('functions must be in 1..256')
    out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=True)
    if (out/'raw.jsonl').exists():raise RuntimeError('Use a fresh output directory')
    build=out/'work';build.mkdir()
    cpus=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpus[0]})
    stock=Path('/opt/bolt/llvm-bolt-stock');patched=Path('/opt/bolt/llvm-bolt-budget')
    env=dict(platform=platform.platform(),cpu=Path('/proc/cpuinfo').read_text(),affinity=[cpus[0]],
             stock=run([stock,'--version']),patched=run([patched,'--version']),
             llvm_revision=Path('LLVM_REVISION').read_text().strip(),ai_assisted=True,
             workload_functions=a.functions,cases_per_function=128,inner_iterations=64,skew_zero_percent=70,
             compiler=run(['clang','--version']),python=sys.version)
    (out/'environment.json').write_text(json.dumps(env,indent=2))
    generate(build/'dispatch.c',functions=a.functions)
    binary=build/'dispatch'
    run(['clang','-O2','-g','-fno-pie','-no-pie','-fno-vectorize','-fno-slp-vectorize',
         '-Wl,--emit-relocs',build/'dispatch.c','-o',binary],out/'compile.log')
    common=['-debug-only=bolt-aligner','-reorder-blocks=ext-tsp','-reorder-functions=none','-align-functions=1',
            '-align-blocks','-block-alignment=64','-align-blocks-threshold=1']
    cases=[('skew',0),('uniform',1),('single',2)]
    summary=[];checks=[]
    for label,mode in cases:
        profile=build/f'{label}.fdata';inst=build/f'{label}.inst'
        run([stock,binary,'-instrument',f'-instrumentation-file={profile}','-o',inst],out/f'{label}-instrument.log')
        run([inst,mode,50000],out/f'{label}-training.log')
        assert profile.exists(),profile
        variants={}
        for name,tool,extra in [('stock',stock,[]),('disabled',patched,['-align-blocks-budget-percent=0']),
                                ('budget',patched,['-align-blocks-budget-percent=8'])]:
            dest=build/f'{label}.{name}'
            run([tool,binary,f'-data={profile}','-o',dest,*common,*extra],out/f'{label}-{name}.log')
            variants[name]=dest
        # A disabled option must leave emitted machine code unchanged.
        expected=run([binary,mode,0])
        for b in variants.values():assert run([b,mode,0])==expected
        hashes={n:text_hash(b,build/f'{label}.{n}.text') for n,b in variants.items()}
        assert hashes['stock']==hashes['disabled'],'disabled option changed .text'
        checks.append(dict(case=label,check='disabled_text_identity',passed=True,hashes=hashes))
        if label == 'skew':
            assert hashes['stock'] != hashes['budget'], 'skew did not trigger a machine-code change'
            assert 'budget pruned' in (out/f'{label}-budget.log').read_text(), 'no budget filtering logged'
        for iterations in [0,1,17,10000]:
            expected=run([binary,mode,iterations])
            for name,b in variants.items():
                assert run([b,mode,iterations])==expected,(label,name,iterations)
                checks.append(dict(case=label,check='output',variant=name,iterations=iterations,passed=True))
        trials=[n for n in variants for _ in range(11)];random.Random(7).shuffle(trials)
        times={n:[] for n in variants}
        expected=run([binary,mode,150000])
        for name in variants:run([variants[name],mode,150000])
        for name in trials:
            t=time.perf_counter();result=run([variants[name],mode,150000]);elapsed=time.perf_counter()-t
            assert result==expected
            times[name].append(elapsed)
            with (out/'raw.jsonl').open('a') as f:f.write(json.dumps(dict(case=label,variant=name,wall_s=elapsed,verified=True))+'\n')
        base=statistics.median(times['stock'])
        for name,vals in times.items():
            summary.append(dict(case=label,variant=name,median_s=statistics.median(vals),min_s=min(vals),max_s=max(vals),
                                speedup=base/statistics.median(vals),repeats=len(vals),text_bytes=(build/f'{label}.{name}.text').stat().st_size))
        print(label,summary[-3:],flush=True)
    # Train on skew, then execute a uniform input distribution to expose drift.
    import shutil
    label='shifted_uniform';mode=1;variants={}
    for name in ['stock','disabled','budget']:
        dest=build/f'{label}.{name}'
        shutil.copy2(build/f'skew.{name}',dest)
        shutil.copy2(build/f'skew.{name}.text',build/f'{label}.{name}.text')
        variants[name]=dest
        for iterations in [0,1,17,10000]:
            assert run([dest,mode,iterations])==run([binary,mode,iterations])
            checks.append(dict(case=label,check='profile_shift_output',variant=name,iterations=iterations,passed=True))
    expected=run([binary,mode,150000]);times={name:[] for name in variants}
    for name in variants:run([variants[name],mode,150000])
    trials=[name for name in variants for _ in range(11)];random.Random(17).shuffle(trials)
    for name in trials:
        t=time.perf_counter();result=run([variants[name],mode,150000]);elapsed=time.perf_counter()-t
        assert result==expected;times[name].append(elapsed)
        with (out/'raw.jsonl').open('a') as f:f.write(json.dumps(dict(case=label,variant=name,wall_s=elapsed,verified=True,training_mode=0,execution_mode=1))+'\n')
    base=statistics.median(times['stock'])
    for name,vals in times.items():
        summary.append(dict(case=label,variant=name,median_s=statistics.median(vals),min_s=min(vals),max_s=max(vals),speedup=base/statistics.median(vals),repeats=len(vals),text_bytes=(build/f'{label}.{name}.text').stat().st_size))
    print(label,summary[-3:],flush=True)
    # Profile absent and align-blocks off are unconditional no-op controls.
    for control,args in [('no_profile',common),('alignment_off',['-align-blocks=false']),
                         ('under_budget',[x.replace('-block-alignment=64','-block-alignment=2') for x in common]+[f'-data={build / "skew.fdata"}'])]:
        hs=[]
        for n,tool,extra in [('stock',stock,[]),('budget',patched,['-align-blocks-budget-percent=8'])]:
            dest=build/f'{control}.{n}'
            run([tool,binary,'-o',dest,*args,*extra],out/f'{control}-{n}.log')
            hs.append(text_hash(dest,build/f'{control}.{n}.text'))
        assert hs[0]==hs[1],control
        checks.append(dict(case=control,check='text_identity',passed=True,sha256=hs[0]))
    tiny_source=build/'tiny.c'
    tiny_source.write_text('#include <stdio.h>\n#include <stdint.h>\nint main(void){uint64_t x=17;for(unsigned i=0;i<100000;++i)x=x*6364136223846793005ULL+1;printf("%llu\\n",(unsigned long long)x);return 0;}\n')
    tiny=build/'tiny';tiny_profile=build/'tiny.fdata';tiny_inst=build/'tiny.inst'
    run(['clang','-O2','-g','-fno-pie','-no-pie','-Wl,--emit-relocs',tiny_source,'-o',tiny])
    run([stock,tiny,'-instrument',f'-instrumentation-file={tiny_profile}','-o',tiny_inst],out/'tiny-instrument.log')
    expected=run([tiny]);assert run([tiny_inst])==expected;hs=[]
    for n,tool,extra in [('stock',stock,[]),('budget',patched,['-align-blocks-budget-percent=8'])]:
        dest=build/f'small_function.{n}'
        run([tool,tiny,f'-data={tiny_profile}','-o',dest,*common,*extra],out/f'small_function-{n}.log')
        assert run([dest])==expected
        hs.append(text_hash(dest,build/f'small_function.{n}.text'))
    assert hs[0]==hs[1],'small function control changed code'
    checks.append(dict(case='small_function',check='text_identity_and_output',passed=True,sha256=hs[0]))
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    (out/'verification.json').write_text(json.dumps(checks,indent=2))
    print('All checks passed',flush=True)

if __name__=='__main__':main()
