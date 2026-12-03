int test_func(void) {
    int mz = 2;
    int v0 = 63;
    int v1 = 51;
    int v2 = 35;
    int v3 = 85;
    int v4 = 8;
    int v5 = 44;
    int v6 = 22;
    int v7 = 84;
    int i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 15; i++) {
        v5 = v5 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
