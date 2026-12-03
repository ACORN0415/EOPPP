int __arr_6286[10];
int test_func(void) {
    int ms = 0;
    int v0 = 2;
    int v1 = 65;
    int v2 = 31;
    int i;
    v2 = 88;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_6286[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
