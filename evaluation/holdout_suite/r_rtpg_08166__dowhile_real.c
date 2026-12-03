int test_func(void) {
    int mv2 = 0;
    int v0 = 66;
    int v1 = 36;
    int v2 = 63;
    int v3 = 79;
    int i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 8; i++) {
        v2 = v2 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
