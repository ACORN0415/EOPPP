int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 40;
    int v1 = 1;
    int v2 = 97;
    int v3 = 11;
    int v4 = 45;
    int v5 = 16;
    int v6 = 32;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 15; i++) {
        v6 = v6 + v5;
    }
    return v0;
}
int main(void) { return test_func(); }
