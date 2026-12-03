int __arr_5177[10];
int test_func(void) {
    short mss = 3;
    int v0 = 66;
    int v1 = 87;
    int v2 = 91;
    int v3 = 60;
    int i;
    
    mss = mss + 1;
    for (i = 0; i < 10; i++) { __arr_5177[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
