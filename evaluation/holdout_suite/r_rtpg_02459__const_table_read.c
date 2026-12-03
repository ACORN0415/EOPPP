const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 40;
    int v1 = 94;
    int v2 = 72;
    int i;
    
    mr = mtab[1];
    for (i = 0; i < 9; i++) {
        v2 = v2 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
