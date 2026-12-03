int __arr_8815[10];
int test_func(void) {
    int v0 = 44;
    int v1 = 77;
    int v2 = 82;
    int v3 = 94;
    int v4 = 66;
    int i;
    for (i = 0; i < 10; i++) { __arr_8815[i] = v3 + i; }
    v2 = v2 + v3;
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
