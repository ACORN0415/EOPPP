int __arr_2327[10];
int test_func(void) {
    int ms = 0;
    int v0 = 82;
    int v1 = 45;
    int v2 = 3;
    int v3 = 96;
    int v4 = 61;
    int v5 = 55;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_2327[i] = v2 + i; }
    v3 = v3 * 3;
    v4 = v4 - v3;
    return v0;
}
int main(void) { return test_func(); }
