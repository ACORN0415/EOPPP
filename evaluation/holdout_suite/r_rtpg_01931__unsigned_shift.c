int __arr_1931[10];
int test_func(void) {
    unsigned mu = 8;
    int v0 = 100;
    int v1 = 54;
    int v2 = 12;
    int i;
    v1 = v1 - v2;
    
    mu = mu >> 1;
    for (i = 0; i < 10; i++) { __arr_1931[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
