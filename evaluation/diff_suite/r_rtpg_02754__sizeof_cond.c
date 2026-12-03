int __arr_2754[10];
int test_func(void) {
    int ms = 0;
    int v0 = 90;
    int v1 = 18;
    int v2 = 9;
    int v3 = 15;
    int v4 = 96;
    int i;
    v3 = v3 * 7;
    v0 = v0 - v2;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_2754[i] = v4 + i; }
    return v0;
}
int main(void) { return test_func(); }
