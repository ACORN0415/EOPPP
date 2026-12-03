int test_func(void) {
    int mz = 2;
    int v0 = 66;
    int v1 = 36;
    int v2 = 63;
    int v3 = 79;
    int i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 8; i++) {
        v2 = v2 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
