enum { ME = 3 };
int test_func(void) {
    int me = 0;
    int v0 = 33;
    int v1 = 40;
    int v2 = 75;
    int i;
    
    me = ME;
    for (i = 0; i < 18; i++) {
        v0 = v0 + v2;
    }
    if (v2 > v2) { v2 = v2; }
    return v0;
}
int main(void) { return test_func(); }
