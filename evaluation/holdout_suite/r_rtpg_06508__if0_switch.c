int test_func(void) {
    int msw = 1;
    int v0 = 74;
    int v1 = 87;
    int v2 = 53;
    int v3 = 93;
    int i;
    v2 = 39;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 19; i++) {
        v3 = v3 + v1;
    }
    if (v3 > v1) { v3 = v1; }
    return v0;
}
int main(void) { return test_func(); }
