int test_func(void) {
    int msw = 1;
    int v0 = 25;
    int v1 = 35;
    int v2 = 85;
    int v3 = 58;
    int v4 = 48;
    int v5 = 4;
    int v6 = 71;
    int v7 = 45;
    int i;
    v7 = v7 - v4;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 18; i++) {
        v0 = v0 + v5;
    }
    return v0;
}
int main(void) { return test_func(); }
