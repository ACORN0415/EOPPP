int __arr_7611[10];
int test_func(void) {
    int v0 = 64;
    int v1 = 77;
    int v2 = 25;
    int i;
    for (i = 0; i < 10; i++) { __arr_7611[i] = v2 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
