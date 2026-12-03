int test_func(void) {
    int msw = 1;
    int v0 = 25;
    int v1 = 91;
    int v2 = 88;
    int i;
    v1 = v1 - v2;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 16; i++) {
        v1 = v1 + v2;
    }
    v1 = v1 + v2;
    return v0;
}
int main(void) { return test_func(); }
