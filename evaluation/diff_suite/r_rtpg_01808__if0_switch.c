int test_func(void) {
    int msw = 1;
    int v0 = 94;
    int v1 = 24;
    int v2 = 6;
    int v3 = 58;
    int i;
    if (v0 > v0) { v0 = v0; }
    v2 = v2 + v0;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 14; i++) {
        v2 = v2 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
