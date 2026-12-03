// BOUNDARY: comparison '<='
void test_func(void) {
    int ms = 0;
    int b70 = 747;
    int z75 = -22;
    int hi18 = 1921;
    int y7 = -12;
    int i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 72; i++) {
        y7 = b70 + hi18;
        if (y7 <= 14) break;
    }
}
int main() { test_func(); return 0; }

