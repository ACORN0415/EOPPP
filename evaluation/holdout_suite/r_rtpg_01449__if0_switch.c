int __arr_1449[10];
int test_func(void) {
    int msw = 1;
    int v0 = 94;
    int v1 = 68;
    int v2 = 66;
    int v3 = 20;
    int v4 = 99;
    int v5 = 48;
    int v6 = 100;
    int i;
    if (v1 > v2) { v1 = v2; }
    v1 = 68;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_1449[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
