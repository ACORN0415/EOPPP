int f(void) {
  int s = 0;
  for (unsigned i = 4294967295u; i != 1u; i += 1u)
    s++;
  return s;
}
int main(void) { return f() != 2; }
