int __arr_6170[10];
int test_func(void) {
    int v0 = 77;
    int v1 = 8;
    int v2 = 93;
    int i;
    for (i = 0; i < 10; i++) { __arr_6170[i] = v0 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
