// A C++ header with a .h suffix: must be parsed as C++.
#include "shape.hpp"

class Legacy : public geo::Shape {
public:
    Legacy();
    geo::Scalar area() const override;
};
