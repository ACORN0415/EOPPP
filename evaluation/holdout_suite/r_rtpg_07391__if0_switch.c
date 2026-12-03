int test_func(void) {
    int msw = 1;
    int v0 = 62;
    int v1 = 0;
    int v2 = 32;
    int v3 = 7;
    int v4 = 99;
    int v5 = 65;
    int v6 = 97;
    int v7 = 6;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 13; i++) {
        v7 = v7 + v1;
    }
    v2 = v2 + v5;
    return v0;
}
int main(void) { return test_func(); }
