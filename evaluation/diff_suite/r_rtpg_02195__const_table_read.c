const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 56;
    int v1 = 17;
    int v2 = 56;
    int v3 = 86;
    int v4 = 72;
    int i;
    
    mr = mtab[1];
    for (i = 0; i < 19; i++) {
        v2 = v2 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
