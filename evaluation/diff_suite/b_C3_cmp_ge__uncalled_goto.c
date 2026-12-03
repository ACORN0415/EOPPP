// BOUNDARY: comparison '>='
void test_func(void) {
    int cur92 = 36472;
    int out85 = 9;
    int x39 = 67;
    int i;
    for (i = 0; i < 76; i++) {
        x39 = x39 - 58;
        out85 = out85 + 1;
        if (x39 >= 1000) break;
    }
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main() { test_func(); return 0; }

