int __arr_1467[10];
int test_func(void) {
    int ms = 0;
    int v0 = 22;
    int v1 = 39;
    int v2 = 34;
    int v3 = 50;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_1467[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
