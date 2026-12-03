// BOUNDARY: operator '*'
void test_func(void) {
    int ma = 1; int mb2 = 2;
    int res11 = 84;
    int z59 = 47;
    int acc15 = 55;
    int i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 21; i++) {
        acc15 = acc15 * res11;
        acc15 = res11 + z59;
    }
}
int main() { test_func(); return 0; }

