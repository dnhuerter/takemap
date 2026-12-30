"""Draws avmapper.icns, the app icon: "tm" in cream on red, the same tile as its sister app. Run by hand; needs Pillow."""
import re
from pathlib import Path

from PIL import Image, ImageDraw

SCALE = 4  # drawn larger for a smooth edge
LETTERS = (
    "M367 395V458H167V395ZM223 307H302V624Q302 641 309 648Q316 654 334 654Q342 654 351 654Q361 654 367 654V717"
    "Q359 717 346 717Q333 717 320 717Q270 717 247 697Q223 677 223 636ZM381 717V395H457V465H451Q460 440 475 422"
    "Q491 405 511 397Q531 388 554 388Q591 388 618 409Q645 431 651 465H641Q647 442 663 425Q678 408 700 398"
    "Q723 388 749 388Q780 388 804 402Q829 415 843 441Q857 467 857 504V717H779V516Q779 484 761 469"
    "Q744 455 720 455Q700 455 686 463Q672 471 665 486Q657 500 657 520V717H581V512Q581 486 565 470"
    "Q549 455 523 455Q506 455 491 463Q477 471 468 486Q459 502 459 525V717Z"
    "M450 466H458V448ZM641 466H651L646 448Z"  # the letters cross themselves here, which would leave two red specks
)


def outlines(path):
    """The points of each closed shape. Knows the commands M, L, H, V, Q and Z."""
    for shape in path.split("Z")[:-1]:
        points = []
        for command, numbers in re.findall(r"([MLHVQ])([^MLHVQ]*)", shape):
            n = [float(v) for v in numbers.split()]
            if command in "ML":
                points += zip(n[::2], n[1::2])
            elif command == "H":
                points.append((n[-1], points[-1][1]))
            elif command == "V":
                points.append((points[-1][0], n[-1]))
            else:
                for x1, y1, x, y in zip(*(n[i::4] for i in range(4))):
                    x0, y0 = points[-1]
                    points += [((1 - t) ** 2 * x0 + 2 * t * (1 - t) * x1 + t * t * x,
                                (1 - t) ** 2 * y0 + 2 * t * (1 - t) * y1 + t * t * y) for t in (i / 16 for i in range(1, 17))]
        yield points


icon = Image.new("RGBA", (1024 * SCALE,) * 2, (190, 38, 22, 0))
draw = ImageDraw.Draw(icon)
draw.rounded_rectangle((74 * SCALE, 74 * SCALE, 950 * SCALE - 1, 950 * SCALE - 1), 192 * SCALE, fill="#be2616")
for shape in outlines(LETTERS):
    draw.polygon([(x * SCALE, y * SCALE) for x, y in shape], fill="#f3f0e7")
icon.resize((1024, 1024), Image.Resampling.LANCZOS).save(Path(__file__).parent / "avmapper.icns")
