int __arr_1614[10];
int test_func(void) {
    int mz = 2;
    int v0 = 77;
    int v1 = 63;
    int v2 = 42;
    int v3 = 58;
    int i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 10; i++) { __arr_1614[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
