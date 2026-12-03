int __arr_2238[10];
int test_func(void) {
    int v0 = 99;
    int v1 = 26;
    int v2 = 49;
    int v3 = 87;
    int v4 = 14;
    int v5 = 83;
    int v6 = 68;
    int v7 = 83;
    int i;
    for (i = 0; i < 10; i++) { __arr_2238[i] = v7 + i; }
    if (v7 > v0) { v7 = v0; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
