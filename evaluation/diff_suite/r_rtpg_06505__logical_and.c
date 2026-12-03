int __arr_6505[10];
int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 74;
    int v1 = 9;
    int v2 = 66;
    int i;
    v1 = v1 + v1;
    v1 = v1 * 6;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 10; i++) { __arr_6505[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
