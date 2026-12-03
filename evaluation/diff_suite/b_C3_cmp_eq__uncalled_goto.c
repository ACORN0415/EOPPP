// BOUNDARY: comparison '=='
void test_func(void) {
    int y99 = 1;
    int val62 = 8;
    int v46 = 7;
    int sum53 = 14;
    int z10 = 50545;
    int i;
    for (i = 0; i < 20; i++) {
        val62 = val62 + 3;
        if (val62 == 50) break;
    }
}
int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }
int main() { test_func(); return 0; }

