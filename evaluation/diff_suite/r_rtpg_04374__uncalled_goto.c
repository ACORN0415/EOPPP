int __arr_4374[10];
int test_func(void) {
    int v0 = 100;
    int v1 = 24;
    int v2 = 89;
    int v3 = 0;
    int v4 = 94;
    int v5 = 24;
    int v6 = 60;
    int v7 = 61;
    int i;
    for (i = 0; i < 10; i++) { __arr_4374[i] = v6 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
