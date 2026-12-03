int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 25;
    int v1 = 91;
    int v2 = 88;
    int i;
    v1 = v1 - v2;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 16; i++) {
        v1 = v1 + v2;
    }
    v1 = v1 + v2;
    return v0;
}
int main(void) { return test_func(); }
