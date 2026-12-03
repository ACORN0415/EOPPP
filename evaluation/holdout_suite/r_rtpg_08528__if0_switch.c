int test_func(void) {
    int msw = 1;
    int v0 = 51;
    int v1 = 75;
    int v2 = 3;
    int v3 = 45;
    int v4 = 27;
    int v5 = 24;
    int v6 = 69;
    int v7 = 91;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 14; i++) {
        v5 = v5 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
