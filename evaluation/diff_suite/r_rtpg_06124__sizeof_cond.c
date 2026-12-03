int __arr_6124[10];
int test_func(void) {
    int ms = 0;
    int v0 = 15;
    int v1 = 29;
    int v2 = 24;
    int v3 = 77;
    int i;
    v3 = v3 + v1;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_6124[i] = v1 + i; }
    v3 = v3 * 9;
    return v0;
}
int main(void) { return test_func(); }
