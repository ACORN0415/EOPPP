// BOUNDARY: for + if (not nested loop)
void test_func(void) {
    int msw = 1;
    int b75 = 36;
    int a81 = 39;
    int v91 = 40;
    int y66 = 42;
    int x66 = 45631;
    int out71 = 70;
    int i;
    if (x66 != 31) {
        a81 = v91 + x66;
    }
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 47; i++) {
        b75 = b75 + 3;
    }
}
int main() { test_func(); return 0; }

