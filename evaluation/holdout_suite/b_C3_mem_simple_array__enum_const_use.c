// BOUNDARY: simple 1D array
int arr[32]; int out[32];
enum { ME = 3 };
void test_func(void) {
    int me = 0;
    int tmp, i;
    
    me = ME;
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

