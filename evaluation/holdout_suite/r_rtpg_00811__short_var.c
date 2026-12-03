int __arr_811[10];
int test_func(void) {
    short mss = 3;
    int v0 = 46;
    int v1 = 25;
    int v2 = 21;
    int v3 = 8;
    int v4 = 32;
    int v5 = 63;
    int i;
    if (v0 > v2) { v0 = v2; }
    
    mss = mss + 1;
    for (i = 0; i < 10; i++) { __arr_811[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
