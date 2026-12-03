int __arr_7308[10];
int test_func(void) {
    int msw = 1;
    int v0 = 16;
    int v1 = 6;
    int v2 = 56;
    int v3 = 63;
    int v4 = 100;
    int v5 = 63;
    int v6 = 51;
    int v7 = 54;
    int i;
    if (v3 > v7) { v3 = v7; }
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_7308[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
