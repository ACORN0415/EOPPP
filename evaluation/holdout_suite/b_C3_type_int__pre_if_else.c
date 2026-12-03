// BOUNDARY: type 'int'
void test_func(void) {
    int mz = 2;
    int x = 10;
    int y = 0, i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

