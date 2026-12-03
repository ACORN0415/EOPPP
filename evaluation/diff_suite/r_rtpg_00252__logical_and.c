int __arr_252[10];
int test_func(void) {
    int ma = 1; int mb2 = 2;
    int v0 = 25;
    int v1 = 15;
    int v2 = 10;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 10; i++) { __arr_252[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
