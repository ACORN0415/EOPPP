int __arr_7611[10];
int test_func(void) {
    int msw = 1;
    int v0 = 64;
    int v1 = 77;
    int v2 = 25;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_7611[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
