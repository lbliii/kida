"""Render two dish names as HTML with the same template."""

from kida import Environment

env = Environment()
row = env.from_string("<li>{{ name }}</li>")


def main() -> None:
    for name in ("Fish & Chips", "<b>Soup</b>"):
        print(row.render(name=name))


if __name__ == "__main__":
    main()
