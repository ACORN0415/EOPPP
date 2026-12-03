int __arr_252[10];
int test_func(void) {
    int v0 = 25;
    int v1 = 15;
    int v2 = 10;
    int i;
    for (i = 0; i < 10; i++) { __arr_252[i] = v1 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
