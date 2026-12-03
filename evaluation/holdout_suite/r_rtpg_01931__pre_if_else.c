int __arr_1931[10];
int test_func(void) {
    int mz = 2;
    int v0 = 100;
    int v1 = 54;
    int v2 = 12;
    int i;
    v1 = v1 - v2;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 10; i++) { __arr_1931[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
