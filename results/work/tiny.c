#include <stdio.h>
#include <stdint.h>
int main(void){uint64_t x=17;for(unsigned i=0;i<100000;++i)x=x*6364136223846793005ULL+1;printf("%llu\n",(unsigned long long)x);return 0;}
