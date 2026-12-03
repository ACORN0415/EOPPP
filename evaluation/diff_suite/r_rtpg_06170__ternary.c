int __arr_6170[10];
int test_func(void) {
    int mt = 5;
    int v0 = 77;
    int v1 = 8;
    int v2 = 93;
    int i;
    
    mt = mt > 3 ? 1 : 2;
    for (i = 0; i < 10; i++) { __arr_6170[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
