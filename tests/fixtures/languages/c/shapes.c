#include "shapes.h"
#include <stdio.h>

int shape_count = 0;
static const fx unit = 1;

static fx clamp_fx(fx v, fx lo, fx hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

fx shape_area(const struct Shape *s) {
    if (s->kind == SHAPE_CIRCLE) {
        return SQUARE(s->width) * 3;
    }
    return clamp_fx(s->width * s->height, 0, 1000);
}

void shape_scale(struct Shape *s, fx factor) {
    s->width *= factor;
    s->height = clamp_fx(s->height * factor, unit, MAX_SHAPES);
}

static void (*on_scale)(struct Shape *, fx) = shape_scale;
