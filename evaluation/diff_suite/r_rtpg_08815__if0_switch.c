int __arr_8815[10];
int test_func(void) {
    int msw = 1;
    int v0 = 44;
    int v1 = 77;
    int v2 = 82;
    int v3 = 94;
    int v4 = 66;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_8815[i] = v3 + i; }
    v2 = v2 + v3;
    return v0;
}
int main(void) { return test_func(); }
