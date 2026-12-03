int test_func(void) {
    int msw = 1;
    int v0 = 33;
    int v1 = 40;
    int v2 = 75;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 18; i++) {
        v0 = v0 + v2;
    }
    if (v2 > v2) { v2 = v2; }
    return v0;
}
int main(void) { return test_func(); }
