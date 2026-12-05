import Foundation

protocol Drawable {
    func draw()
}

class Shape: Drawable {
    var name: String = ""

    init(name: String) {
        self.name = name
    }

    func draw() {
        render()
        Logger.shared.log("draw")
    }

    func render() {}
}

final class Circle: Shape {
    override func draw() {
        super.draw()
    }
}

struct Point: Equatable {
    let x: Int

    static func origin() -> Point {
        return Point(x: 0)
    }
}

enum Direction {
    case north, south
}

actor Counter {
    var value = 0

    func increment() {
        value += 1
    }
}

extension Point: Drawable {
    func draw() {
        let local = Point.origin()
        _ = local
    }
}

typealias Coord = Point

func makeCircle() -> Shape {
    let c = Circle(name: "c")
    c.draw()
    return c
}
