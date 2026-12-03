int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 49;
    int v1 = 22;
    int v2 = 73;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 19; i++) {
        v0 = v0 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
