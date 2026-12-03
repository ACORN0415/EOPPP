int test_func(void) {
    float mf = 1.5f;
    int v0 = 19;
    int v1 = 41;
    int v2 = 90;
    int v3 = 26;
    int i;
    if (v1 > v3) { v1 = v3; }
    
    mf = mf + 1;
    for (i = 0; i < 20; i++) {
        v0 = v0 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
