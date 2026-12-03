int __arr_9303[10];
int test_func(void) {
    int ms = 0;
    int v0 = 8;
    int v1 = 50;
    int v2 = 76;
    int v3 = 29;
    int v4 = 43;
    int v5 = 10;
    int i;
    if (v3 > v0) { v3 = v0; }
    v4 = v4 * 10;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_9303[i] = v3 + i; }
    return v0;
}
int main(void) { return test_func(); }
