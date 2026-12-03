int __arr_3991[10];
int test_func(void) {
    int mz = 2;
    int v0 = 53;
    int v1 = 35;
    int v2 = 32;
    int v3 = 14;
    int i;
    v1 = v1 * 3;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 10; i++) { __arr_3991[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
