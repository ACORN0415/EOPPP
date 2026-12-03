int test_func(void) {
    int v0 = 42;
    int v1 = 98;
    int v2 = 45;
    int v3 = 76;
    int v4 = 76;
    int v5 = 31;
    int v6 = 54;
    int i;
    v3 = v3 - v1;
    if (v4 > v4) { v4 = v4; }
    for (i = 0; i < 13; i++) {
        v6 = v6 + v5;
    }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
