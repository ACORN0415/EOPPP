int __arr_3712[10];
int test_func(void) {
    int v0 = 52;
    int v1 = 89;
    int v2 = 73;
    int v3 = 89;
    int i;
    v1 = v1 * 5;
    for (i = 0; i < 10; i++) { __arr_3712[i] = v2 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
