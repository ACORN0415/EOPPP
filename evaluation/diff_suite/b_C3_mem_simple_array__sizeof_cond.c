// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int ms = 0;
    int tmp, i;
    
    ms = sizeof(int); if (ms == 4) { ms = 1; }
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

