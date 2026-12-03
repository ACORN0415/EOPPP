int test_func(void) {
    int msw = 1;
    int v0 = 77;
    int v1 = 78;
    int v2 = 68;
    int v3 = 15;
    int v4 = 80;
    int v5 = 44;
    int i;
    v0 = v0 - v2;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 6; i++) {
        v5 = v5 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
