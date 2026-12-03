int test_func(void) {
    int mz = 2;
    int v0 = 77;
    int v1 = 78;
    int v2 = 68;
    int v3 = 15;
    int v4 = 80;
    int v5 = 44;
    int i;
    v0 = v0 - v2;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 6; i++) {
        v5 = v5 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
