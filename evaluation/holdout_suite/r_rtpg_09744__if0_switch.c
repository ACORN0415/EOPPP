int __arr_9744[10];
int test_func(void) {
    int msw = 1;
    int v0 = 0;
    int v1 = 100;
    int v2 = 15;
    int v3 = 43;
    int v4 = 18;
    int v5 = 18;
    int v6 = 79;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_9744[i] = v5 + i; }
    v5 = v5 + v3;
    return v0;
}
int main(void) { return test_func(); }
