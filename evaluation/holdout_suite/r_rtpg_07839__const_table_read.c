const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 66;
    int v1 = 31;
    int v2 = 33;
    int v3 = 20;
    int v4 = 52;
    int v5 = 62;
    int v6 = 30;
    int i;
    v5 = v5 * 10;
    v5 = v5 - v6;
    
    mr = mtab[1];
    for (i = 0; i < 12; i++) {
        v2 = v2 + v0;
    }
    v2 = v2 + v0;
    return v0;
}
int main(void) { return test_func(); }
