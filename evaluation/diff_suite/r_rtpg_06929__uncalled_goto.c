int __arr_6929[10];
int test_func(void) {
    int v0 = 0;
    int v1 = 55;
    int v2 = 25;
    int v3 = 29;
    int v4 = 25;
    int v5 = 27;
    int i;
    for (i = 0; i < 10; i++) { __arr_6929[i] = v4 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
