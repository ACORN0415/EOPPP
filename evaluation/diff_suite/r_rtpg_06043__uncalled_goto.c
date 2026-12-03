int test_func(void) {
    int v0 = 92;
    int v1 = 30;
    int v2 = 78;
    int v3 = 96;
    int v4 = 34;
    int v5 = 18;
    int v6 = 9;
    int v7 = 28;
    int i;
    v0 = v0 - v7;
    for (i = 0; i < 7; i++) {
        v5 = v5 + v3;
    }
    v2 = 34;
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
