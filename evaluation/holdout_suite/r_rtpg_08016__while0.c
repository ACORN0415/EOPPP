int test_func(void) {
    int md0 = 0;
    int v0 = 68;
    int v1 = 9;
    int v2 = 29;
    int v3 = 2;
    int v4 = 14;
    int v5 = 89;
    int i;
    
    while (0) { md0 = 1; }
    for (i = 0; i < 13; i++) {
        v1 = v1 + v1;
    }
    return v0;
}
int main(void) { return test_func(); }
