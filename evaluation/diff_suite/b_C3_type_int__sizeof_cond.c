// BOUNDARY: type 'int'
void test_func(void) {
    int ms = 0;
    int x = 10;
    int y = 0, i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

