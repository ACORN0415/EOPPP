int __arr_8815[10];
int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 44;
    int v1 = 77;
    int v2 = 82;
    int v3 = 94;
    int v4 = 66;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 10; i++) { __arr_8815[i] = v3 + i; }
    v2 = v2 + v3;
    return v0;
}
int main(void) { return test_func(); }
