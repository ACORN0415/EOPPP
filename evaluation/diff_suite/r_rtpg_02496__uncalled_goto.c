int __arr_2496[10];
int test_func(void) {
    int v0 = 38;
    int v1 = 80;
    int v2 = 57;
    int v3 = 89;
    int v4 = 3;
    int i;
    v3 = v3 + v4;
    for (i = 0; i < 10; i++) { __arr_2496[i] = v1 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
