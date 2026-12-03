int __arr_3402[10];
int test_func(void) {
    int v0 = 0;
    int v1 = 61;
    int v2 = 96;
    int v3 = 56;
    int v4 = 10;
    int i;
    v4 = v4 * 7;
    v1 = v1 + v1;
    for (i = 0; i < 10; i++) { __arr_3402[i] = v1 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
