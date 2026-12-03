int __arr_9821[10];
int test_func(void) {
    int msw = 1;
    int v0 = 50;
    int v1 = 65;
    int v2 = 39;
    int v3 = 49;
    int v4 = 63;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_9821[i] = v4 + i; }
    return v0;
}
int main(void) { return test_func(); }
