int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 40;
    int v1 = 98;
    int v2 = 19;
    int v3 = 45;
    int v4 = 17;
    int v5 = 50;
    int i;
    v0 = 0;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 20; i++) {
        v2 = v2 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
