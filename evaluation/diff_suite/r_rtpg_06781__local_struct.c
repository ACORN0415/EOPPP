int __arr_6781[10];
int test_func(void) {
    struct { int a; int b; } ls;
    int v0 = 89;
    int v1 = 24;
    int v2 = 92;
    int v3 = 53;
    int i;
    
    ls.a = 1;
    for (i = 0; i < 10; i++) { __arr_6781[i] = v3 + i; }
    return v0;
}
int main(void) { return test_func(); }
