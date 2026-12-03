int __arr_1567[10];
int test_func(void) {
    int ms = 0;
    int v0 = 65;
    int v1 = 46;
    int v2 = 52;
    int v3 = 50;
    int v4 = 43;
    int v5 = 29;
    int v6 = 42;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_1567[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
