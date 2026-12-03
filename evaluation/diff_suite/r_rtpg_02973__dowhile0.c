int test_func(void) {
    int mv = 0;
    int v0 = 18;
    int v1 = 66;
    int v2 = 75;
    int v3 = 29;
    int i;
    
    do { mv = 1; } while (0);
    for (i = 0; i < 20; i++) {
        v1 = v1 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
