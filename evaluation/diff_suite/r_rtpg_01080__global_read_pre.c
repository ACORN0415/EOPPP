int mg = 3;
int test_func(void) {
    int mgv = 0;
    int v0 = 48;
    int v1 = 51;
    int v2 = 56;
    int i;
    
    mgv = mg;
    for (i = 0; i < 9; i++) {
        v1 = v1 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
