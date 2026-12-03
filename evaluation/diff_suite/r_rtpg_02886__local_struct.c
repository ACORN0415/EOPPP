int test_func(void) {
    struct { int a; int b; } ls;
    int v0 = 70;
    int v1 = 76;
    int v2 = 79;
    int v3 = 88;
    int i;
    v0 = v0 * 6;
    
    ls.a = 1;
    for (i = 0; i < 7; i++) {
        v2 = v2 + v2;
    }
    v3 = v3 + v0;
    return v0;
}
int main(void) { return test_func(); }
