int __arr_6505[10];
const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 74;
    int v1 = 9;
    int v2 = 66;
    int i;
    v1 = v1 + v1;
    v1 = v1 * 6;
    
    mr = mtab[1];
    for (i = 0; i < 10; i++) { __arr_6505[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
