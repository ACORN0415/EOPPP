// BOUNDARY: comparison '<'
void test_func(void) {
    int msw = 1;
    int sum52 = 28;
    int prev5 = -26;
    int y16 = 90;
    int dat70 = 56;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 31; i++) {
        y16 = y16 + 5;
        if (y16 < -42) break;
    }
}
int main() { test_func(); return 0; }

