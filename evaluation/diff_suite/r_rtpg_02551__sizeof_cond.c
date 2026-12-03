int __arr_2551[10];
int test_func(void) {
    int ms = 0;
    int v0 = 44;
    int v1 = 49;
    int v2 = 65;
    int v3 = 15;
    int v4 = 31;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_2551[i] = v2 + i; }
    if (v1 > v3) { v1 = v3; }
    return v0;
}
int main(void) { return test_func(); }
