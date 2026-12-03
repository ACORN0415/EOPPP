int test_func(void) {
    int md0 = 0;
    int v0 = 40;
    int v1 = 94;
    int v2 = 72;
    int i;
    
    while (0) { md0 = 1; }
    for (i = 0; i < 9; i++) {
        v2 = v2 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
