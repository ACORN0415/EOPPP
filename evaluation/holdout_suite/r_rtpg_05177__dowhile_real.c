int __arr_5177[10];
int test_func(void) {
    int mv2 = 0;
    int v0 = 66;
    int v1 = 87;
    int v2 = 91;
    int v3 = 60;
    int i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 10; i++) { __arr_5177[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
