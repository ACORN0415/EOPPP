// BOUNDARY: type 'int'
void test_func(void) {
    int lr[2] = {1, 2}; int mlr = 0;
    int x = 10;
    int y = 0, i;
    
    mlr = lr[1];
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

