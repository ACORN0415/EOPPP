int __arr_4891[10];
int test_func(void) {
    int mv2 = 0;
    int v0 = 42;
    int v1 = 14;
    int v2 = 85;
    int v3 = 77;
    int v4 = 73;
    int i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 10; i++) { __arr_4891[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
