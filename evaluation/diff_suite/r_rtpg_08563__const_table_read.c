const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 7;
    int v1 = 10;
    int v2 = 27;
    int v3 = 61;
    int v4 = 39;
    int v5 = 64;
    int i;
    if (v4 > v5) { v4 = v5; }
    v0 = v0 + v1;
    v2 = 70;
    
    mr = mtab[1];
    for (i = 0; i < 15; i++) {
        v1 = v1 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
