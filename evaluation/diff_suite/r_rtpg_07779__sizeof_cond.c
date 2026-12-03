int __arr_7779[10];
int test_func(void) {
    int ms = 0;
    int v0 = 4;
    int v1 = 46;
    int v2 = 74;
    int v3 = 29;
    int i;
    v3 = 68;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_7779[i] = v3 + i; }
    return v0;
}
int main(void) { return test_func(); }
