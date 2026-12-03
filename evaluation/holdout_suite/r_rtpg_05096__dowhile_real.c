int test_func(void) {
    int mv2 = 0;
    int v0 = 5;
    int v1 = 27;
    int v2 = 49;
    int v3 = 31;
    int i;
    
    do { mv2 = mv2 + 1; } while (mv2 < 3);
    for (i = 0; i < 17; i++) {
        v2 = v2 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
