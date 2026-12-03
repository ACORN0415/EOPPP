int test_func(void) {
    int v0 = 55;
    int v1 = 72;
    int v2 = 75;
    int i;
    for (i = 0; i < 17; i++) {
        v2 = v2 + v2;
    }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
