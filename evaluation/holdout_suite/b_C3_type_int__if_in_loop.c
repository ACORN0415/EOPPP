// BOUNDARY: type 'int'
void test_func(void) {
    int mq = 0;
    int x = 10;
    int y = 0, i;
    for (i = 0; i < 19; i++) {
        if (i > 2) { mq = mq + 1; } y = y + 1; }
}
int main() { test_func(); return 0; }

