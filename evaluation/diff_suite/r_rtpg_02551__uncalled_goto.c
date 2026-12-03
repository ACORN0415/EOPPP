int __arr_2551[10];
int test_func(void) {
    int v0 = 44;
    int v1 = 49;
    int v2 = 65;
    int v3 = 15;
    int v4 = 31;
    int i;
    for (i = 0; i < 10; i++) { __arr_2551[i] = v2 + i; }
    if (v1 > v3) { v1 = v3; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
