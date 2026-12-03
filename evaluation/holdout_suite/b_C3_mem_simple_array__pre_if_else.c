// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int mz = 2;
    int tmp, i;
    
    if (mz > 1) { mz = 3; } else { mz = 4; }
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

