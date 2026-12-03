int __arr_6858[10];
int test_func(void) {
    int msw = 1;
    int v0 = 16;
    int v1 = 87;
    int v2 = 45;
    int v3 = 63;
    int v4 = 20;
    int i;
    v2 = v2 - v3;
    v1 = v1 * 10;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_6858[i] = v1 + i; }
    v1 = 89;
    return v0;
}
int main(void) { return test_func(); }
