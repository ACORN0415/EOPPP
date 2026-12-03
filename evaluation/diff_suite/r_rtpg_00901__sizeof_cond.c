int test_func(void) {
    int ms = 0;
    int v0 = 94;
    int v1 = 86;
    int v2 = 5;
    int v3 = 3;
    int v4 = 98;
    int v5 = 5;
    int v6 = 23;
    int v7 = 40;
    int i;
    v2 = 37;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 19; i++) {
        v6 = v6 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
