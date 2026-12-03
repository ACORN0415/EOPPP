int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 65;
    int v1 = 52;
    int v2 = 76;
    int v3 = 62;
    int v4 = 12;
    int v5 = 44;
    int v6 = 20;
    int i;
    if (v0 > v3) { v0 = v3; }
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 7; i++) {
        v3 = v3 + v4;
    }
    return v0;
}
int main(void) { return test_func(); }
