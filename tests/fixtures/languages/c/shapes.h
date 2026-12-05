/* Shapes API (C). */
#ifndef SHAPES_H
#define SHAPES_H

#define MAX_SHAPES 16
#define SQUARE(x) ((x) * (x))

typedef int fx;

enum ShapeKind { SHAPE_CIRCLE, SHAPE_RECT };

union Value {
    int i;
    float f;
};

struct Shape {
    enum ShapeKind kind;
    fx width;
    fx height;
};

typedef struct Point {
    fx x, y;
} Point;

extern int shape_count;

fx shape_area(const struct Shape *s);
void shape_scale(struct Shape *s, fx factor);

#endif
