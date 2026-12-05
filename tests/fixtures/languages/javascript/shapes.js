import { clamp } from "./util.js";

class Base {
  area() {
    return 0;
  }
}

class Square extends Base {
  constructor(size) {
    super();
    this.size = size;
  }

  area() {
    return clamp(this.size * this.size);
  }
}

function build() {
  return new Square(2);
}

const twice = (n) => n * 2;

export { build, twice };
