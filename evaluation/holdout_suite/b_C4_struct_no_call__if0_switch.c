// BOUNDARY: no recursion
void test_func(void) {
    int msw = 1;
    int lo1 = 6;
    int tmp87 = 9;
    int out46 = 4;
    int cur72 = 36;
    int cnt16 = 23237;
    int lo71 = 8;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 21; i++) {
        lo71 = lo71 - 11;
        lo71 = lo71 + cur72;
        lo71 = tmp87 + -30;
        lo71 = lo71 + 4;
    }
}
int main() { test_func(); return 0; }

