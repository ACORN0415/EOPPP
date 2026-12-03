int __arr_6858[10];
int test_func(void) {
    int v0 = 16;
    int v1 = 87;
    int v2 = 45;
    int v3 = 63;
    int v4 = 20;
    int i;
    v2 = v2 - v3;
    v1 = v1 * 10;
    for (i = 0; i < 10; i++) { __arr_6858[i] = v1 + i; }
    v1 = 89;
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
