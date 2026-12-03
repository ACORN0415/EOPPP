int __arr_1467[10];
int test_func(void) {
    int msw = 1;
    int v0 = 22;
    int v1 = 39;
    int v2 = 34;
    int v3 = 50;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_1467[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
