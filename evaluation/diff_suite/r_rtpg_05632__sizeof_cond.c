int test_func(void) {
    int ms = 0;
    int v0 = 72;
    int v1 = 16;
    int v2 = 80;
    int v3 = 64;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 19; i++) {
        v1 = v1 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
