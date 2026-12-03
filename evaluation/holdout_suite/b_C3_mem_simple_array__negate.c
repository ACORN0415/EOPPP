// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int mn = 5;
    int tmp, i;
    
    mn = -mn;
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

