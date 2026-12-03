int __arr_5776[10];
int test_func(void) {
    int msw = 1;
    int v0 = 68;
    int v1 = 88;
    int v2 = 99;
    int v3 = 89;
    int v4 = 68;
    int v5 = 69;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_5776[i] = v3 + i; }
    return v0;
}
int main(void) { return test_func(); }
