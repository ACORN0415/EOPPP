int __arr_2015[10];
int test_func(void) {
    int msw = 1;
    int v0 = 36;
    int v1 = 5;
    int v2 = 99;
    int v3 = 47;
    int v4 = 57;
    int v5 = 43;
    int v6 = 38;
    int v7 = 64;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_2015[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
