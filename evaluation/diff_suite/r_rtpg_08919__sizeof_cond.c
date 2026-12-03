int test_func(void) {
    int ms = 0;
    int v0 = 85;
    int v1 = 62;
    int v2 = 16;
    int v3 = 3;
    int v4 = 68;
    int v5 = 81;
    int i;
    v3 = v3 - v1;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 11; i++) {
        v5 = v5 + v5;
    }
    v4 = 53;
    return v0;
}
int main(void) { return test_func(); }
