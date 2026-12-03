// BOUNDARY: type 'int'
int mgw;
void test_func(void) {
    int x = 10;
    int y = 0, i;
    
    mgw = 1;
    for (i = 0; i < 19; i++) { y = y + 1; }
}
int main() { test_func(); return 0; }

