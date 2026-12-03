int test_func(void) {
    int msw = 1;
    int v0 = 92;
    int v1 = 30;
    int v2 = 78;
    int v3 = 96;
    int v4 = 34;
    int v5 = 18;
    int v6 = 9;
    int v7 = 28;
    int i;
    v0 = v0 - v7;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 7; i++) {
        v5 = v5 + v3;
    }
    v2 = 34;
    return v0;
}
int main(void) { return test_func(); }
