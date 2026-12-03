int __arr_6170[10];
int test_func(void) {
    int ms = 0;
    int v0 = 77;
    int v1 = 8;
    int v2 = 93;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_6170[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
