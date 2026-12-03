int __arr_1467[10];
int test_func(void) {
    int v0 = 22;
    int v1 = 39;
    int v2 = 34;
    int v3 = 50;
    int i;
    for (i = 0; i < 10; i++) { __arr_1467[i] = v2 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
