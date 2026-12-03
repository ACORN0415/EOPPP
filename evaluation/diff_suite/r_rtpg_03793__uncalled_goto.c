int __arr_3793[10];
int test_func(void) {
    int v0 = 32;
    int v1 = 31;
    int v2 = 74;
    int v3 = 0;
    int v4 = 6;
    int v5 = 23;
    int i;
    v4 = 13;
    v1 = v1 + v4;
    v1 = v1 - v0;
    for (i = 0; i < 10; i++) { __arr_3793[i] = v3 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
