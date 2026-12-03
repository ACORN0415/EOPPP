int test_func(void) {
    int msw = 1;
    int v0 = 55;
    int v1 = 72;
    int v2 = 75;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 17; i++) {
        v2 = v2 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
