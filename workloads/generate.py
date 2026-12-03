"""Generate a deterministic integer dispatch workload; no undefined arithmetic."""
from pathlib import Path

def generate(path, functions=24, cases=128):
    lines=['#include <stdint.h>','#include <stdio.h>','#include <stdlib.h>',
           'typedef uint64_t (*Fn)(uint64_t, unsigned);']
    for f in range(functions):
        lines.append(f'__attribute__((noinline)) uint64_t kernel{f}(uint64_t x, unsigned mode) {{ uint64_t r=x|1; for(unsigned j=0;j<64;++j) {{ r=r*UINT64_C(6364136223846793005)+1; unsigned op=(unsigned)(r>>32)%128; if(mode==2 || (mode==0 && (r>>48)%100<90)) op=0; switch(op) {{')
        for c in range(cases):
            lines.append(f'case {c}:')
            for j in range(4):
                value=(f+1)*100003+(c+1)*1009+j*7919
                lines.append(f'x ^= x >> {7+j}; x *= UINT64_C({value|1}); x += UINT64_C({value*3});')
            lines.append('break;')
        lines.append('} } return x; }')
    lines.append('static Fn kernels[] = {'+','.join(f'kernel{f}' for f in range(functions))+'};')
    lines.append('''int main(int argc,char **argv) {
 unsigned mode=argc>1 ? (unsigned)strtoul(argv[1],0,0):0;
 uint64_t iterations=argc>2 ? strtoull(argv[2],0,0):1000000;
 uint64_t x=17, r=12345;
 for(uint64_t i=0;i<iterations;++i) {
  r=r*UINT64_C(6364136223846793005)+1;
  x=kernels[(r>>16)%'''+str(functions)+'''](x,mode);
 }
 printf("%llu\\n",(unsigned long long)x); return 0;
}''')
    Path(path).write_text('\n'.join(lines)+'\n')

if __name__=='__main__':
    import sys
    generate(sys.argv[1])
