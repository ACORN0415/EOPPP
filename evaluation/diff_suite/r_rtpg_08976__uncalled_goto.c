int __arr_8976[10];
int test_func(void) {
    int v0 = 99;
    int v1 = 99;
    int v2 = 62;
    int v3 = 98;
    int v4 = 48;
    int v5 = 92;
    int i;
    for (i = 0; i < 10; i++) { __arr_8976[i] = v4 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
