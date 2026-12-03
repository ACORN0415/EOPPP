int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 12;
    int v1 = 10;
    int v2 = 35;
    int v3 = 53;
    int i;
    if (v1 > v2) { v1 = v2; }
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 14; i++) {
        v2 = v2 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
