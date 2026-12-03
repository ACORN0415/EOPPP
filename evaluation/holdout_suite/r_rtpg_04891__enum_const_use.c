int __arr_4891[10];
enum { ME = 3 };
int test_func(void) {
    int me = 0;
    int v0 = 42;
    int v1 = 14;
    int v2 = 85;
    int v3 = 77;
    int v4 = 73;
    int i;
    
    me = ME;
    for (i = 0; i < 10; i++) { __arr_4891[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
