int __arr_3032[10];
int test_func(void) {
    int v0 = 52;
    int v1 = 1;
    int v2 = 62;
    int v3 = 34;
    int v4 = 64;
    int v5 = 22;
    int v6 = 16;
    int i;
    for (i = 0; i < 10; i++) { __arr_3032[i] = v2 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
