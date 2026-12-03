int __arr_6286[10];
int test_func(void) {
    int msw = 1;
    int v0 = 2;
    int v1 = 65;
    int v2 = 31;
    int i;
    v2 = 88;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_6286[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
