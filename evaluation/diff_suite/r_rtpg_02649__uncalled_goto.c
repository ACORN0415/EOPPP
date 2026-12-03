int __arr_2649[10];
int test_func(void) {
    int v0 = 45;
    int v1 = 89;
    int v2 = 15;
    int v3 = 87;
    int v4 = 0;
    int v5 = 64;
    int v6 = 67;
    int i;
    v1 = v1 * 7;
    for (i = 0; i < 10; i++) { __arr_2649[i] = v3 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
