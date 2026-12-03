int __arr_8815[10];
int test_func(void) {
    int ms = 0;
    int v0 = 44;
    int v1 = 77;
    int v2 = 82;
    int v3 = 94;
    int v4 = 66;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_8815[i] = v3 + i; }
    v2 = v2 + v3;
    return v0;
}
int main(void) { return test_func(); }
