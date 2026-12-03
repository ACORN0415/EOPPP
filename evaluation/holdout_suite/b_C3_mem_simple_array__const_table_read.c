// BOUNDARY: simple 1D array
int arr[32]; int out[32];
const int mtab[2] = {1, 2};
void test_func(void) {
    int mr = 0;
    int tmp, i;
    
    mr = mtab[1];
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

