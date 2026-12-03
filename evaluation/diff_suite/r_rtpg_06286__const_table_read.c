int __arr_6286[10];
const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 2;
    int v1 = 65;
    int v2 = 31;
    int i;
    v2 = 88;
    
    mr = mtab[1];
    for (i = 0; i < 10; i++) { __arr_6286[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
