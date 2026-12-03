// BOUNDARY: type 'int'
void test_func(void) {
    unsigned mu = 8;
    int x = 10;
    int y = 0, i;
    
    mu = mu >> 1;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

