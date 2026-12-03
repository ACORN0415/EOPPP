int test_func(void) {
    int msw = 1;
    int v0 = 63;
    int v1 = 51;
    int v2 = 35;
    int v3 = 85;
    int v4 = 8;
    int v5 = 44;
    int v6 = 22;
    int v7 = 84;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 15; i++) {
        v5 = v5 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
