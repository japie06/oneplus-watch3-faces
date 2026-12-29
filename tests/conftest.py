import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
FACES = {"starter": ROOT / "src/watch3faces/starter", "dark-active": ROOT / "examples/dark-active"}


@pytest.fixture(scope="session", params=list(FACES))
def built(request, tmp_path_factory):
    """Each example face, with both versions built."""
    from watch3faces import chip, design, sprites, wear
    face, out = design.load(FACES[request.param]), tmp_path_factory.mktemp(request.param.replace("-", "_"))
    with sprites.Painter(face.fonts) as painter:
        chip.build(face, painter, out / "chip")
        wear.build(face, painter, out / "wear")
        yield face, painter, out
