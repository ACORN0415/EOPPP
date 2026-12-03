int __arr_4565[10];
int test_func(void) {
    int v0 = 53;
    int v1 = 92;
    int v2 = 94;
    int v3 = 1;
    int v4 = 26;
    int v5 = 74;
    int v6 = 70;
    int v7 = 7;
    int i;
    v5 = v5 - v6;
    for (i = 0; i < 10; i++) { __arr_4565[i] = v6 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
