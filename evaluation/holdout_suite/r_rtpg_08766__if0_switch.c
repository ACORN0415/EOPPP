int __arr_8766[10];
int test_func(void) {
    int msw = 1;
    int v0 = 2;
    int v1 = 18;
    int v2 = 42;
    int v3 = 43;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_8766[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
