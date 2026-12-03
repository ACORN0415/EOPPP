int __arr_3386[10];
int test_func(void) {
    int v0 = 85;
    int v1 = 20;
    int v2 = 92;
    int v3 = 90;
    int v4 = 98;
    int v5 = 95;
    int v6 = 55;
    int v7 = 26;
    int i;
    v5 = 49;
    v4 = v4 + v5;
    for (i = 0; i < 10; i++) { __arr_3386[i] = v7 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
