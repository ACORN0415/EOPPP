int __arr_6185[10];
int test_func(void) {
    int msw = 1;
    int v0 = 12;
    int v1 = 26;
    int v2 = 86;
    int v3 = 90;
    int v4 = 92;
    int i;
    if (v4 > v1) { v4 = v1; }
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_6185[i] = v4 + i; }
    return v0;
}
int main(void) { return test_func(); }
