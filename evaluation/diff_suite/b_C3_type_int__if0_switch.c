// BOUNDARY: type 'int'
void test_func(void) {
    int msw = 1;
    int x = 10;
    int y = 0, i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

