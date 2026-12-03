int __arr_811[10];
int test_func(void) {
    int msw = 1;
    int v0 = 46;
    int v1 = 25;
    int v2 = 21;
    int v3 = 8;
    int v4 = 32;
    int v5 = 63;
    int i;
    if (v0 > v2) { v0 = v2; }
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_811[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
