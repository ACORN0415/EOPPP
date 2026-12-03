int __arr_1153[10];
int test_func(void) {
    int v0 = 18;
    int v1 = 73;
    int v2 = 38;
    int v3 = 46;
    int i;
    for (i = 0; i < 10; i++) { __arr_1153[i] = v2 + i; }
    v3 = v3 - v0;
    v3 = v3 * 2;
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
