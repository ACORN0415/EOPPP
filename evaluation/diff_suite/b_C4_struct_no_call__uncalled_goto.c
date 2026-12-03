// BOUNDARY: no recursion
void test_func(void) {
    int lo1 = 6;
    int tmp87 = 9;
    int out46 = 4;
    int cur72 = 36;
    int cnt16 = 23237;
    int lo71 = 8;
    int i;
    for (i = 0; i < 21; i++) {
        lo71 = lo71 - 11;
        lo71 = lo71 + cur72;
        lo71 = tmp87 + -30;
        lo71 = lo71 + 4;
    }
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main() { test_func(); return 0; }

