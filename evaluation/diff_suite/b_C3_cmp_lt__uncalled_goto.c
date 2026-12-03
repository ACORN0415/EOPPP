// BOUNDARY: comparison '<'
void test_func(void) {
    int sum52 = 28;
    int prev5 = -26;
    int y16 = 90;
    int dat70 = 56;
    int i;
    for (i = 0; i < 31; i++) {
        y16 = y16 + 5;
        if (y16 < -42) break;
    }
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main() { test_func(); return 0; }

