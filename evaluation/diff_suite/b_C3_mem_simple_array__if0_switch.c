// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int msw = 1;
    int tmp, i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

