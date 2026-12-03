// BOUNDARY: type 'int'
void test_func(void) {
    int mv2 = 0;
    int x = 10;
    int y = 0, i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

