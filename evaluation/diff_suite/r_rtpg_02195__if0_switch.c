int test_func(void) {
    int msw = 1;
    int v0 = 56;
    int v1 = 17;
    int v2 = 56;
    int v3 = 86;
    int v4 = 72;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 19; i++) {
        v2 = v2 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
