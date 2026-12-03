// BOUNDARY: comparison '>'
void test_func(void) {
    int lo46 = -17;
    int cur71 = 7;
    int cnt12 = 9;
    int tmp41 = 26;
    int i;
    for (i = 0; i < 67; i++) {
        cur71 = cur71 + 4;
        if (cur71 > 200) break;
    }
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main() { test_func(); return 0; }

