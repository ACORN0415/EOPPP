// BOUNDARY: type 'int'
void test_func(void) {
    struct { int a; int b; } ls;
    int x = 10;
    int y = 0, i;
    
    ls.a = 1;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

