// BOUNDARY: comparison '<'
void test_func(void) {
    int ms = 0;
    int sum52 = 28;
    int prev5 = -26;
    int y16 = 90;
    int dat70 = 56;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 31; i++) {
        y16 = y16 + 5;
        if (y16 < -42) break;
    }
}
int main() { test_func(); return 0; }

