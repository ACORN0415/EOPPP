/* Signed comparisons include defined C cases whose subtraction overflows. */
#include <limits.h>
int lhs[121] = {INT_MIN,INT_MIN,INT_MIN,INT_MIN,INT_MIN,INT_MIN,INT_MIN,INT_MIN,INT_MIN,INT_MIN,INT_MIN,-2147483647,-2147483647,-2147483647,-2147483647,-2147483647,-2147483647,-2147483647,-2147483647,-2147483647,-2147483647,-2147483647,-1073741824,-1073741824,-1073741824,-1073741824,-1073741824,-1073741824,-1073741824,-1073741824,-1073741824,-1073741824,-1073741824,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,-1,0,0,0,0,0,0,0,0,0,0,0,1,1,1,1,1,1,1,1,1,1,1,2,2,2,2,2,2,2,2,2,2,2,1073741823,1073741823,1073741823,1073741823,1073741823,1073741823,1073741823,1073741823,1073741823,1073741823,1073741823,2147483646,2147483646,2147483646,2147483646,2147483646,2147483646,2147483646,2147483646,2147483646,2147483646,2147483646,2147483647,2147483647,2147483647,2147483647,2147483647,2147483647,2147483647,2147483647,2147483647,2147483647,2147483647};
int rhs[121] = {INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647,INT_MIN,-2147483647,-1073741824,-2,-1,0,1,2,1073741823,2147483646,2147483647};
int result[121];
int compare_gt(int a, int b) { if (a > b) return 1; return 0; }
void boundary_gt(void) {
  for (int i = 0; i < 121; i++) result[i] = compare_gt(lhs[i], rhs[i]);
}
int compare_ge(int a, int b) { if (a >= b) return 1; return 0; }
void boundary_ge(void) {
  for (int i = 0; i < 121; i++) result[i] = compare_ge(lhs[i], rhs[i]);
}
int compare_lt(int a, int b) { if (a < b) return 1; return 0; }
void boundary_lt(void) {
  for (int i = 0; i < 121; i++) result[i] = compare_lt(lhs[i], rhs[i]);
}
int compare_le(int a, int b) { if (a <= b) return 1; return 0; }
void boundary_le(void) {
  for (int i = 0; i < 121; i++) result[i] = compare_le(lhs[i], rhs[i]);
}
int compare_eq(int a, int b) { if (a == b) return 1; return 0; }
void boundary_eq(void) {
  for (int i = 0; i < 121; i++) result[i] = compare_eq(lhs[i], rhs[i]);
}
int compare_ne(int a, int b) { if (a != b) return 1; return 0; }
void boundary_ne(void) {
  for (int i = 0; i < 121; i++) result[i] = compare_ne(lhs[i], rhs[i]);
}
int main(void) {
  boundary_gt(); boundary_ge(); boundary_lt(); boundary_le(); boundary_eq(); boundary_ne();
  return 0;
}
