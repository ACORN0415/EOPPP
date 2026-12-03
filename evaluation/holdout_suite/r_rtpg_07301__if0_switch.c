int test_func(void) {
    int msw = 1;
    int v0 = 83;
    int v1 = 94;
    int v2 = 2;
    int v3 = 41;
    int v4 = 39;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 20; i++) {
        v3 = v3 + v4;
    }
    return v0;
}
int main(void) { return test_func(); }
