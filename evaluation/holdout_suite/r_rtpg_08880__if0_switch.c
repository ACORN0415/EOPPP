int test_func(void) {
    int msw = 1;
    int v0 = 55;
    int v1 = 100;
    int v2 = 94;
    int v3 = 28;
    int i;
    v2 = v2 * 5;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 5; i++) {
        v1 = v1 + v3;
    }
    v2 = v2 - v1;
    return v0;
}
int main(void) { return test_func(); }
