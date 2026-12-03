int test_func(void) {
    int msw = 1;
    int v0 = 49;
    int v1 = 22;
    int v2 = 73;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 19; i++) {
        v0 = v0 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
