int __arr_3991[10];
enum { ME = 3 };
int test_func(void) {
    int me = 0;
    int v0 = 53;
    int v1 = 35;
    int v2 = 32;
    int v3 = 14;
    int i;
    v1 = v1 * 3;
    
    me = ME;
    for (i = 0; i < 10; i++) { __arr_3991[i] = v0 + i; }
    return v0;
}
int main(void) { return test_func(); }
