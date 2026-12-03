int __arr_1567[10];
int test_func(void) {
    int v0 = 65;
    int v1 = 46;
    int v2 = 52;
    int v3 = 50;
    int v4 = 43;
    int v5 = 29;
    int v6 = 42;
    int i;
    for (i = 0; i < 10; i++) { __arr_1567[i] = v1 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
