int __arr_6289[10];
int test_func(void) {
    int ms = 0;
    int v0 = 62;
    int v1 = 17;
    int v2 = 54;
    int i;
    v1 = v1 * 7;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 10; i++) { __arr_6289[i] = v1 + i; }
    v2 = v2 + v0;
    return v0;
}
int main(void) { return test_func(); }
