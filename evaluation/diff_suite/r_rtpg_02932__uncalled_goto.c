int __arr_2932[10];
int test_func(void) {
    int v0 = 83;
    int v1 = 43;
    int v2 = 44;
    int v3 = 100;
    int v4 = 45;
    int v5 = 50;
    int v6 = 84;
    int i;
    v5 = v5 - v4;
    for (i = 0; i < 10; i++) { __arr_2932[i] = v2 + i; }
    v3 = v3 * 10;
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
