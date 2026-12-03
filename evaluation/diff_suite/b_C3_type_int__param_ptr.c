// BOUNDARY: type 'int'
void test_func(int *mp) {
    int x = 10;
    int y = 0, i;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(0); return 0; }

