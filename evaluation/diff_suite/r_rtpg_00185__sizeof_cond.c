int __arr_185[10];
int test_func(void) {
    int ms = 0;
    int v0 = 17;
    int v1 = 40;
    int v2 = 99;
    int v3 = 29;
    int v4 = 42;
    int i;
    v3 = 10;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_185[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
