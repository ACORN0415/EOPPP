int __arr_7611[10];
const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 64;
    int v1 = 77;
    int v2 = 25;
    int i;
    
    mr = mtab[1];
    for (i = 0; i < 10; i++) { __arr_7611[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
