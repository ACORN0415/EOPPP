int __arr_2015[10];
int test_func(void) {
    int ms = 0;
    int v0 = 36;
    int v1 = 5;
    int v2 = 99;
    int v3 = 47;
    int v4 = 57;
    int v5 = 43;
    int v6 = 38;
    int v7 = 64;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_2015[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
