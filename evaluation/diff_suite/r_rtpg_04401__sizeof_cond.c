int __arr_4401[10];
int test_func(void) {
    int ms = 0;
    int v0 = 16;
    int v1 = 82;
    int v2 = 32;
    int v3 = 10;
    int v4 = 92;
    int v5 = 34;
    int v6 = 22;
    int v7 = 58;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_4401[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
