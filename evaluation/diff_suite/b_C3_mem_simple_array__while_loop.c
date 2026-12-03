// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int tmp, i;
    i = 0; while (i < 32) {
        tmp = arr[i] + 7;
        out[i] = tmp;
        i++;
    }
}
int main() { test_func(); return 0; }

