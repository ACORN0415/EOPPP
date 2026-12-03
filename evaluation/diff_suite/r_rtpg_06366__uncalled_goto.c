int __arr_6366[10];
int test_func(void) {
    int v0 = 77;
    int v1 = 65;
    int v2 = 96;
    int v3 = 26;
    int v4 = 19;
    int v5 = 9;
    int i;
    v0 = v0 + v4;
    for (i = 0; i < 10; i++) { __arr_6366[i] = v3 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
