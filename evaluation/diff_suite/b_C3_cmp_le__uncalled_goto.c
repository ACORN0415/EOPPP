// BOUNDARY: comparison '<='
void test_func(void) {
    int b70 = 747;
    int z75 = -22;
    int hi18 = 1921;
    int y7 = -12;
    int i;
    for (i = 0; i < 72; i++) {
        y7 = b70 + hi18;
        if (y7 <= 14) break;
    }
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main() { test_func(); return 0; }

