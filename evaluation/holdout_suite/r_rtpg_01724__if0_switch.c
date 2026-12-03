int test_func(void) {
    int msw = 1;
    int v0 = 14;
    int v1 = 17;
    int v2 = 34;
    int v3 = 70;
    int v4 = 5;
    int v5 = 39;
    int v6 = 10;
    int v7 = 39;
    int i;
    v3 = v3 * 3;
    if (v2 > v5) { v2 = v5; }
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 13; i++) {
        v1 = v1 + v4;
    }
    return v0;
}
int main(void) { return test_func(); }
