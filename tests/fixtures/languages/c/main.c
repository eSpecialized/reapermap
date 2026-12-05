#include "shapes.h"

int main(void) {
    struct Shape s = { SHAPE_RECT, 2, 3 };
    Point p = { 0, 0 };
    shape_scale(&s, 2);
    printf("%d %d\n", shape_area(&s), p.x);
    return 0;
}
