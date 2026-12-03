int test_func(void) {
    int mv = 0;
    int v0 = 25;
    int v1 = 91;
    int v2 = 88;
    int i;
    v1 = v1 - v2;
    
    do { mv = 1; } while (0);
    for (i = 0; i < 16; i++) {
        v1 = v1 + v2;
    }
    v1 = v1 + v2;
    return v0;
}
int main(void) { return test_func(); }
