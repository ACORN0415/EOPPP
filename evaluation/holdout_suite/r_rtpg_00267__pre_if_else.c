int test_func(void) {
    int mz = 2;
    int v0 = 54;
    int v1 = 20;
    int v2 = 3;
    int i;
    v2 = v2 - v0;
    v2 = v2 + v2;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 11; i++) {
        v2 = v2 + v0;
    }
    v1 = 61;
    return v0;
}
int main(void) { return test_func(); }
