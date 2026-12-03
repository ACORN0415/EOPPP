// BOUNDARY: type 'int'
enum { ME = 3 };
void test_func(void) {
    int me = 0;
    int x = 10;
    int y = 0, i;
    
    me = ME;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

