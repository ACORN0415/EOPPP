int __arr_6781[10];
int test_func(void) {
    int v0 = 89;
    int v1 = 24;
    int v2 = 92;
    int v3 = 53;
    int i;
    for (i = 0; i < 10; i++) { __arr_6781[i] = v3 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
