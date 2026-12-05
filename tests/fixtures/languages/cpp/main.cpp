#include "shape.hpp"
#include <memory>

using namespace geo;

static double total(const std::vector<std::unique_ptr<Shape>>& shapes) {
    double sum = 0;
    for (const auto& s : shapes) sum += s->area();
    return sum;
}

int main() {
    std::vector<std::unique_ptr<Shape>> shapes;
    shapes.push_back(std::make_unique<Circle>(2.0));
    Rect* r = new Rect(1.0, 2.0);
    shapes.emplace_back(r);
    geo::Shape::count();
    double radius = Circle(1.0).r_;
    return static_cast<int>(total(shapes) + radius) + Shape::count();
}
