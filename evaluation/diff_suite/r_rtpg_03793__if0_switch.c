int __arr_3793[10];
int test_func(void) {
    int msw = 1;
    int v0 = 32;
    int v1 = 31;
    int v2 = 74;
    int v3 = 0;
    int v4 = 6;
    int v5 = 23;
    int i;
    v4 = 13;
    v1 = v1 + v4;
    v1 = v1 - v0;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_3793[i] = v3 + i; }
    return v0;
}
int main(void) { return test_func(); }
