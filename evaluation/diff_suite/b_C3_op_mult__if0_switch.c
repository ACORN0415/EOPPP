// BOUNDARY: operator '*'
void test_func(void) {
    int msw = 1;
    int res11 = 84;
    int z59 = 47;
    int acc15 = 55;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 21; i++) {
        acc15 = acc15 * res11;
        acc15 = res11 + z59;
    }
}
int main() { test_func(); return 0; }

