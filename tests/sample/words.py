"""The sample's block: the count of words of the small list, from the records on standard input."""

import sys


def main() -> None:
    """Prints one line with the value of `words` of `inputs/small`."""
    for line in sys.stdin.read().splitlines():
        fields = line.split("\t")
        if fields[:2] == ["inputs/small", "words"]:
            print(f"The small list has {fields[2]} words.")


if __name__ == "__main__":
    main()
