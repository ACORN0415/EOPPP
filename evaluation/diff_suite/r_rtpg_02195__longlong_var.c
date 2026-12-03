int test_func(void) {
    long long ml = 3;
    int v0 = 56;
    int v1 = 17;
    int v2 = 56;
    int v3 = 86;
    int v4 = 72;
    int i;
    
    ml = ml + 1;
    for (i = 0; i < 19; i++) {
        v2 = v2 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
