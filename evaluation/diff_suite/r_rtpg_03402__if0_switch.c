int __arr_3402[10];
int test_func(void) {
    int msw = 1;
    int v0 = 0;
    int v1 = 61;
    int v2 = 96;
    int v3 = 56;
    int v4 = 10;
    int i;
    v4 = v4 * 7;
    v1 = v1 + v1;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_3402[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
