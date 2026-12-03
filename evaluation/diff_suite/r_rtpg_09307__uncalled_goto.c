int __arr_9307[10];
int test_func(void) {
    int v0 = 60;
    int v1 = 5;
    int v2 = 43;
    int i;
    v0 = 33;
    if (v0 > v0) { v0 = v0; }
    for (i = 0; i < 10; i++) { __arr_9307[i] = v1 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
