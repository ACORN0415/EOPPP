int __arr_6524[10];
int test_func(void) {
    int mv2 = 0;
    int v0 = 5;
    int v1 = 86;
    int v2 = 9;
    int v3 = 22;
    int i;
    v1 = v1 * 2;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 10; i++) { __arr_6524[i] = v0 + i; }
    v2 = 100;
    v1 = v1 - v2;
    return v0;
}
int main(void) { return test_func(); }
