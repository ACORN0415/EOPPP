int test_func(void) {
    short mss = 3;
    int v0 = 24;
    int v1 = 28;
    int v2 = 56;
    int v3 = 13;
    int v4 = 8;
    int v5 = 12;
    int v6 = 50;
    int v7 = 87;
    int i;
    v0 = v0 - v6;
    
    mss = mss + 1;
    for (i = 0; i < 12; i++) {
        v7 = v7 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
