const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 51;
    int v1 = 75;
    int v2 = 3;
    int v3 = 45;
    int v4 = 27;
    int v5 = 24;
    int v6 = 69;
    int v7 = 91;
    int i;
    
    mr = mtab[1];
    for (i = 0; i < 14; i++) {
        v5 = v5 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
