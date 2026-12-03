int test_func(void) {
    int mz = 2;
    int v0 = 14;
    int v1 = 17;
    int v2 = 34;
    int v3 = 70;
    int v4 = 5;
    int v5 = 39;
    int v6 = 10;
    int v7 = 39;
    int i;
    v3 = v3 * 3;
    if (v2 > v5) { v2 = v5; }
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 13; i++) {
        v1 = v1 + v4;
    }
    return v0;
}
int main(void) { return test_func(); }
