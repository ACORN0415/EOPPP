const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 33;
    int v1 = 40;
    int v2 = 75;
    int i;
    
    mr = mtab[1];
    for (i = 0; i < 18; i++) {
        v0 = v0 + v2;
    }
    if (v2 > v2) { v2 = v2; }
    return v0;
}
int main(void) { return test_func(); }
