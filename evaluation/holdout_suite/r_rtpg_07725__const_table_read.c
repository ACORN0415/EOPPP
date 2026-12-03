const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 60;
    int v1 = 45;
    int v2 = 93;
    int v3 = 64;
    int v4 = 59;
    int v5 = 36;
    int i;
    v2 = v2 - v1;
    
    mr = mtab[1];
    for (i = 0; i < 12; i++) {
        v0 = v0 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
