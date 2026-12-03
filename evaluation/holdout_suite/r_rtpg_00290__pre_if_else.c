int __arr_290[10];
int test_func(void) {
    int mz = 2;
    int v0 = 89;
    int v1 = 22;
    int v2 = 40;
    int v3 = 36;
    int v4 = 54;
    int v5 = 38;
    int i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 10; i++) { __arr_290[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
