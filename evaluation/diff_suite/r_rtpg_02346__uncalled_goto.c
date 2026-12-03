int __arr_2346[10];
int test_func(void) {
    int v0 = 76;
    int v1 = 65;
    int v2 = 22;
    int v3 = 97;
    int v4 = 4;
    int i;
    v0 = v0 - v3;
    for (i = 0; i < 10; i++) { __arr_2346[i] = v4 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
