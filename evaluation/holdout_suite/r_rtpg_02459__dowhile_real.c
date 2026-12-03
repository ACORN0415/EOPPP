int test_func(void) {
    int mv2 = 0;
    int v0 = 40;
    int v1 = 94;
    int v2 = 72;
    int i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 9; i++) {
        v2 = v2 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
