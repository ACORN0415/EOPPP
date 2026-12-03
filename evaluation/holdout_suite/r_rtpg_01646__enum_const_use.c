int __arr_1646[10];
enum { ME = 3 };
int test_func(void) {
    int me = 0;
    int v0 = 5;
    int v1 = 46;
    int v2 = 24;
    int v3 = 25;
    int i;
    
    me = ME;
    for (i = 0; i < 10; i++) { __arr_1646[i] = v0 + i; }
    v1 = v1 * 6;
    return v0;
}
int main(void) { return test_func(); }
