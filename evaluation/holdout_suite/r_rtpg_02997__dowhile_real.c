int test_func(void) {
    int mv2 = 0;
    int v0 = 2;
    int v1 = 9;
    int v2 = 29;
    int v3 = 32;
    int v4 = 85;
    int v5 = 28;
    int v6 = 26;
    int i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 7; i++) {
        v5 = v5 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
