// BOUNDARY: type 'int'
void test_func(void) {
    int md = 8;
    int x = 10;
    int y = 0, i;
    
    md = md / 2;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

