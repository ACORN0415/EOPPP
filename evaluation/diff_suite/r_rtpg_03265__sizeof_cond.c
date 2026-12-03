int test_func(void) {
    int ms = 0;
    int v0 = 97;
    int v1 = 10;
    int v2 = 91;
    int i;
    v0 = v0 - v2;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 7; i++) {
        v2 = v2 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
