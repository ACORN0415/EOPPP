int __arr_4277[10];
int test_func(void) {
    int ms = 0;
    int v0 = 4;
    int v1 = 44;
    int v2 = 24;
    int v3 = 84;
    int v4 = 83;
    int v5 = 72;
    int v6 = 25;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_4277[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
