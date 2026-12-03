int __arr_9821[10];
int test_func(void) {
    int v0 = 50;
    int v1 = 65;
    int v2 = 39;
    int v3 = 49;
    int v4 = 63;
    int i;
    for (i = 0; i < 10; i++) { __arr_9821[i] = v4 + i; }
    return v0;
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main(void) { return test_func(); }
