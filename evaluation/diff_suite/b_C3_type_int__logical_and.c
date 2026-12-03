// BOUNDARY: type 'int'
void test_func(void) {
    int ma = 1; int mb2 = 2;
    int x = 10;
    int y = 0, i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

