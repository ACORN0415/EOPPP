int __arr_185[10];
int test_func(void) {
    int msw = 1;
    int v0 = 17;
    int v1 = 40;
    int v2 = 99;
    int v3 = 29;
    int v4 = 42;
    int i;
    v3 = 10;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_185[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
