int __arr_6218[10];
int test_func(void) {
    int msw = 1;
    int v0 = 7;
    int v1 = 45;
    int v2 = 15;
    int i;
    v1 = v1 + v1;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 10; i++) { __arr_6218[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
