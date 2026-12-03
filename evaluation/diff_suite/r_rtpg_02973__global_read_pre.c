int mg = 3;
int test_func(void) {
    int mgv = 0;
    int v0 = 18;
    int v1 = 66;
    int v2 = 75;
    int v3 = 29;
    int i;
    
    mgv = mg;
    for (i = 0; i < 20; i++) {
        v1 = v1 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
