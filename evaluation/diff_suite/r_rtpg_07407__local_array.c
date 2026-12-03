int test_func(void) {
    int la[4];
    int v0 = 28;
    int v1 = 90;
    int v2 = 2;
    int i;
    if (v0 > v1) { v0 = v1; }
    v1 = v1 * 5;
    
    la[0] = 1;
    for (i = 0; i < 5; i++) {
        v0 = v0 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
