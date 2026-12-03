int __arr_5845[10];
int test_func(void) {
    int v0 = 75;
    int v1 = 79;
    int v2 = 83;
    int v3 = 25;
    int v4 = 59;
    int v5 = 20;
    int v6 = 28;
    int v7 = 88;
    int i;
    for (i = 0; i < 10; i++) { __arr_5845[i] = v0 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
