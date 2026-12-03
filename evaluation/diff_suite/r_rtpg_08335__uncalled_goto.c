int __arr_8335[10];
int test_func(void) {
    int v0 = 60;
    int v1 = 79;
    int v2 = 5;
    int v3 = 76;
    int v4 = 35;
    int v5 = 25;
    int v6 = 54;
    int i;
    if (v0 > v4) { v0 = v4; }
    v3 = 7;
    for (i = 0; i < 10; i++) { __arr_8335[i] = v5 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
