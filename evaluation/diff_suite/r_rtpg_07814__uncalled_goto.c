int __arr_7814[10];
int test_func(void) {
    int v0 = 83;
    int v1 = 98;
    int v2 = 95;
    int v3 = 94;
    int v4 = 41;
    int v5 = 47;
    int v6 = 93;
    int i;
    for (i = 0; i < 10; i++) { __arr_7814[i] = v2 + i; }
    v1 = v1 * 8;
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
