int __arr_6952[10];
int test_func(void) {
    int v0 = 86;
    int v1 = 91;
    int v2 = 14;
    int v3 = 27;
    int v4 = 33;
    int v5 = 39;
    int v6 = 84;
    int v7 = 50;
    int i;
    for (i = 0; i < 10; i++) { __arr_6952[i] = v3 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
