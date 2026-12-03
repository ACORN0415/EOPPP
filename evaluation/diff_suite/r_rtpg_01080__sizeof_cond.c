int test_func(void) {
    int ms = 0;
    int v0 = 48;
    int v1 = 51;
    int v2 = 56;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 9; i++) {
        v1 = v1 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
