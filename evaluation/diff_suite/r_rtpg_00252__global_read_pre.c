int __arr_252[10];
int mg = 3;
int test_func(void) {
    int mgv = 0;
    int v0 = 25;
    int v1 = 15;
    int v2 = 10;
    int i;
    
    mgv = mg;
    for (i = 0; i < 10; i++) { __arr_252[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
