// BOUNDARY: type 'int'
void test_func(void) {
    float mf = 1.5f;
    int x = 10;
    int y = 0, i;
    
    mf = mf + 1;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

