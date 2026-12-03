int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 94;
    int v1 = 95;
    int v2 = 7;
    int v3 = 57;
    int v4 = 30;
    int i;
    v1 = v1 + v3;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 16; i++) {
        v3 = v3 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
