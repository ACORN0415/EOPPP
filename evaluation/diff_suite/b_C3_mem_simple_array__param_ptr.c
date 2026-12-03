// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(int *mp) {
    int tmp, i;
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(0); return 0; }

