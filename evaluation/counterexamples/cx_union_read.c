union U {int x;}; union U g={3}; int f(void){return g.x;}
int main(void){return f();}
