int __arr_1614[10];
int test_func(void) {
    int mv2 = 0;
    int v0 = 77;
    int v1 = 63;
    int v2 = 42;
    int v3 = 58;
    int i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 10; i++) { __arr_1614[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
