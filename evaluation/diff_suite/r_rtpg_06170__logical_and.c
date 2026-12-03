int __arr_6170[10];
int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 77;
    int v1 = 8;
    int v2 = 93;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 10; i++) { __arr_6170[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
