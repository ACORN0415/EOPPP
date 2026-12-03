int test_func(void) {
    int msw = 1;
    int v0 = 98;
    int v1 = 9;
    int v2 = 92;
    int v3 = 98;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 5; i++) {
        v1 = v1 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
