// BOUNDARY: type 'int'
void test_func(void) {
    int mv = 0;
    int x = 10;
    int y = 0, i;
    
    do { mv = 1; } while (0);
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

