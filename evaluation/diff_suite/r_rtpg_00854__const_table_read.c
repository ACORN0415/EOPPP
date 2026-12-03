const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 99;
    int v1 = 48;
    int v2 = 41;
    int i;
    v2 = v2 * 8;
    v1 = v1 - v2;
    
    mr = mtab[1];
    for (i = 0; i < 17; i++) {
        v0 = v0 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
