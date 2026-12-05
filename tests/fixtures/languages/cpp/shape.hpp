#pragma once
#include <string>
#include <vector>

#define SHAPE_API

namespace geo {

using Scalar = double;
typedef std::vector<Scalar> Scalars;

enum class Kind { Circle, Rect };

class Shape {
public:
    Shape(std::string name);
    virtual ~Shape();
    virtual Scalar area() const = 0;
    const std::string& name() const { return name_; }
    static int count();

protected:
    std::string name_;
    Kind kind_;
};

struct Circle : public Shape {
    explicit Circle(Scalar r) : Shape("circle"), r_(r) {}
    Scalar area() const override;
    Scalar r_;
};

class Rect final : public Shape {
public:
    Rect(Scalar w, Scalar h);
    Scalar area() const override;
private:
    Scalar w_, h_;
};

template <typename T>
T clampValue(T v, T lo, T hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

}  // namespace geo
