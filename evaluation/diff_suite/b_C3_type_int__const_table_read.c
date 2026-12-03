// BOUNDARY: type 'int'
const int mtab[2] = {1, 2};
void test_func(void) {
    int mr = 0;
    int x = 10;
    int y = 0, i;
    
    mr = mtab[1];
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

