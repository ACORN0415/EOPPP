int __arr_2778[10];
int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 93;
    int v1 = 62;
    int v2 = 84;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 10; i++) { __arr_2778[i] = v0 + i; }
    v2 = v2 + v1;
    return v0;
}
int main(void) { return test_func(); }
