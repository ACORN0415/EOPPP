int test_func(void) {
    int msw = 1;
    int v0 = 18;
    int v1 = 66;
    int v2 = 75;
    int v3 = 29;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 20; i++) {
        v1 = v1 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
