int __arr_3697[10];
int test_func(void) {
    struct { int a; int b; } ls;
    int v0 = 98;
    int v1 = 5;
    int v2 = 67;
    int v3 = 38;
    int i;
    v3 = 27;
    
    ls.a = 1;
    for (i = 0; i < 10; i++) { __arr_3697[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
