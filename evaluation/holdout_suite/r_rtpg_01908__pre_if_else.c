int test_func(void) {
    int mz = 2;
    int v0 = 16;
    int v1 = 74;
    int v2 = 77;
    int v3 = 86;
    int v4 = 3;
    int v5 = 28;
    int v6 = 32;
    int i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 6; i++) {
        v3 = v3 + v6;
    }
    return v0;
}
int main(void) { return test_func(); }
