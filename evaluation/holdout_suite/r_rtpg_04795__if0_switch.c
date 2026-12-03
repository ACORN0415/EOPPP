int __arr_4795[10];
int test_func(void) {
    int msw = 1;
    int v0 = 40;
    int v1 = 51;
    int v2 = 50;
    int v3 = 17;
    int v4 = 53;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_4795[i] = v3 + i; }
    v3 = v3 - v0;
    return v0;
}
int main(void) { return test_func(); }
