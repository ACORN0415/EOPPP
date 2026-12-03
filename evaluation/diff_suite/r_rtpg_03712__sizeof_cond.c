int __arr_3712[10];
int test_func(void) {
    int ms = 0;
    int v0 = 52;
    int v1 = 89;
    int v2 = 73;
    int v3 = 89;
    int i;
    v1 = v1 * 5;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_3712[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
