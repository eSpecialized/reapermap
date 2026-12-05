#include "shape.hpp"

namespace geo {

static int g_count = 0;

Shape::Shape(std::string name) : name_(std::move(name)) { ++g_count; }

Shape::~Shape() { --g_count; }

int Shape::count() { return g_count; }

Scalar Circle::area() const {
    return clampValue<Scalar>(3.14159 * r_ * r_, 0.0, 1e9);
}

Rect::Rect(Scalar w, Scalar h) : Shape("rect"), w_(w), h_(h) {}

Scalar Rect::area() const { return w_ * h_; }

}  // namespace geo
