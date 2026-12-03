// BOUNDARY: type 'int'
int mg = 3;
void test_func(void) {
    int mgv = 0;
    int x = 10;
    int y = 0, i;
    
    mgv = mg;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

