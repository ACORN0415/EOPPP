int test_func(void) {
    int v0 = 94;
    int v1 = 86;
    int v2 = 5;
    int v3 = 3;
    int v4 = 98;
    int v5 = 5;
    int v6 = 23;
    int v7 = 40;
    int i;
    v2 = 37;
    for (i = 0; i < 19; i++) {
        v6 = v6 + v3;
    }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
