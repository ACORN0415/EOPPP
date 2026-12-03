int __arr_3364[10];
int test_func(void) {
    int v0 = 9;
    int v1 = 47;
    int v2 = 62;
    int v3 = 12;
    int v4 = 4;
    int v5 = 82;
    int v6 = 79;
    int i;
    v2 = v2 + v6;
    v1 = v1 * 10;
    if (v3 > v6) { v3 = v6; }
    for (i = 0; i < 10; i++) { __arr_3364[i] = v4 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
