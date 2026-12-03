int __arr_2531[10];
int test_func(void) {
    int ms = 0;
    int v0 = 37;
    int v1 = 58;
    int v2 = 6;
    int v3 = 31;
    int v4 = 54;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_2531[i] = v2 + i; }
    v1 = v1 * 4;
    v4 = v4 - v2;
    return v0;
}
int main(void) { return test_func(); }
