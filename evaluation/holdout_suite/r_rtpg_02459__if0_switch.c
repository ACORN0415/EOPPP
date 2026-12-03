int test_func(void) {
    int msw = 1;
    int v0 = 40;
    int v1 = 94;
    int v2 = 72;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 9; i++) {
        v2 = v2 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
