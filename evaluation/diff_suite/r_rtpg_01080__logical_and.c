int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 48;
    int v1 = 51;
    int v2 = 56;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 9; i++) {
        v1 = v1 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
