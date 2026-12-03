int __arr_252[10];
int test_func(void) {
    float mf = 1.5f;
    int v0 = 25;
    int v1 = 15;
    int v2 = 10;
    int i;
    
    mf = mf + 1;
    for (i = 0; i < 10; i++) { __arr_252[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
