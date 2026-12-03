// BOUNDARY: comparison '<='
void test_func(void) {
    int msw = 1;
    int b70 = 747;
    int z75 = -22;
    int hi18 = 1921;
    int y7 = -12;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 72; i++) {
        y7 = b70 + hi18;
        if (y7 <= 14) break;
    }
}
int main() { test_func(); return 0; }

