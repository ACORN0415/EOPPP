int __arr_7198[10];
int test_func(void) {
    int msw = 1;
    int v0 = 54;
    int v1 = 47;
    int v2 = 22;
    int v3 = 75;
    int v4 = 32;
    int i;
    v0 = v0 * 3;
    v0 = v0 - v3;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_7198[i] = v2 + i; }
    if (v3 > v2) { v3 = v2; }
    return v0;
}
int main(void) { return test_func(); }
