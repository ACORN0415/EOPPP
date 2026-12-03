int __arr_7779[10];
int test_func(void) {
    int v0 = 4;
    int v1 = 46;
    int v2 = 74;
    int v3 = 29;
    int i;
    v3 = 68;
    for (i = 0; i < 10; i++) { __arr_7779[i] = v3 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
