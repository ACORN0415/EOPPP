int __arr_162[10];
int test_func(void) {
    int v0 = 63;
    int v1 = 49;
    int v2 = 51;
    int v3 = 36;
    int v4 = 61;
    int v5 = 12;
    int i;
    v0 = 64;
    for (i = 0; i < 10; i++) { __arr_162[i] = v4 + i; }
    if (v3 > v5) { v3 = v5; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
