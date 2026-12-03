const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 77;
    int v1 = 78;
    int v2 = 68;
    int v3 = 15;
    int v4 = 80;
    int v5 = 44;
    int i;
    v0 = v0 - v2;
    
    mr = mtab[1];
    for (i = 0; i < 6; i++) {
        v5 = v5 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
