int test_func(void) {
    int mv2 = 0;
    int v0 = 24;
    int v1 = 28;
    int v2 = 56;
    int v3 = 13;
    int v4 = 8;
    int v5 = 12;
    int v6 = 50;
    int v7 = 87;
    int i;
    v0 = v0 - v6;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 12; i++) {
        v7 = v7 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
