const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 5;
    int v1 = 27;
    int v2 = 49;
    int v3 = 31;
    int i;
    
    mr = mtab[1];
    for (i = 0; i < 17; i++) {
        v2 = v2 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
