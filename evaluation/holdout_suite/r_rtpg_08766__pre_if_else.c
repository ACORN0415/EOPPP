int __arr_8766[10];
int test_func(void) {
    int mz = 2;
    int v0 = 2;
    int v1 = 18;
    int v2 = 42;
    int v3 = 43;
    int i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 10; i++) { __arr_8766[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
