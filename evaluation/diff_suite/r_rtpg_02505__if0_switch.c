int __arr_2505[10];
int test_func(void) {
    int msw = 1;
    int v0 = 32;
    int v1 = 53;
    int v2 = 24;
    int i;
    v1 = v1 - v2;
    v1 = 14;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_2505[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
