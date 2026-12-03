int __arr_7901[10];
int test_func(void) {
    int msw = 1;
    int v0 = 57;
    int v1 = 23;
    int v2 = 98;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_7901[i] = v1 + i; }
    if (v2 > v1) { v2 = v1; }
    v2 = v2 - v0;
    return v0;
}
int main(void) { return test_func(); }
