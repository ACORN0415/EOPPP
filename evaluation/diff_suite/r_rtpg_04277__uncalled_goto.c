int __arr_4277[10];
int test_func(void) {
    int v0 = 4;
    int v1 = 44;
    int v2 = 24;
    int v3 = 84;
    int v4 = 83;
    int v5 = 72;
    int v6 = 25;
    int i;
    for (i = 0; i < 10; i++) { __arr_4277[i] = v2 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
