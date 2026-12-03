int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 46;
    int v1 = 45;
    int v2 = 80;
    int i;
    v0 = v0 - v2;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 16; i++) {
        v2 = v2 + v1;
    }
    v1 = 67;
    return v0;
}
int main(void) { return test_func(); }
