from collections import OrderedDict

DEFAULT_SIZE = 3


class Base:
    def area(self) -> float:
        return 0.0


class Square(Base):
    def __init__(self, size: int = DEFAULT_SIZE):
        self.size = size

    def area(self) -> float:
        return helper(self.size)


def helper(n: int) -> float:
    return float(n * n)


def build() -> Square:
    return Square(2)
