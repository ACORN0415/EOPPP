int __arr_4495[10];
enum { ME = 3 };
int test_func(void) {
    int me = 0;
    int v0 = 58;
    int v1 = 91;
    int v2 = 19;
    int i;
    
    me = ME;
    for (i = 0; i < 10; i++) { __arr_4495[i] = v2 + i; }
    v2 = v2 - v1;
    return v0;
}
int main(void) { return test_func(); }
