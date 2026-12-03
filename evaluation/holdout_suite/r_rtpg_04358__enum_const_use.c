int __arr_4358[10];
enum { ME = 3 };
int test_func(void) {
    int me = 0;
    int v0 = 66;
    int v1 = 72;
    int v2 = 60;
    int i;
    
    me = ME;
    for (i = 0; i < 10; i++) { __arr_4358[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
