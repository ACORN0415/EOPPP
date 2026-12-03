int test_func(void) {
    int ms = 0;
    int v0 = 22;
    int v1 = 20;
    int v2 = 67;
    int v3 = 34;
    int v4 = 0;
    int v5 = 8;
    int i;
    v1 = v1 * 5;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 14; i++) {
        v3 = v3 + v3;
    }
    if (v5 > v5) { v5 = v5; }
    return v0;
}
int main(void) { return test_func(); }
