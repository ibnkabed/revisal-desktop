import sys

import pytest

from rd import flyout


def test_the_page_keeps_its_size_on_every_screen():
    assert flyout.fit((0, 0, 1024, 720), 1) == (460, 640, 1.0)
    assert flyout.fit((0, 0, 3840, 2016), 3) == (1380, 1920, 1.0)
    width, height, zoom = flyout.fit((0, 0, 1920, 1008), 1.75)       # a laptop with large text
    assert height <= 1008 and zoom < 1 and abs(height / (1.75 * zoom) - 640) < 1 and abs(width / (1.75 * zoom) - 460) < 1


def test_it_stays_inside_the_screen():
    assert flyout.place((0, 0, 1024, 720), (460, 640), None)[0] + 460 <= 1024
    x, y = flyout.place((0, 0, 1024, 720), (460, 640), (1000, 725, 1016, 741))
    assert x + 460 <= 1024 and 0 <= y and y + 640 <= 720


@pytest.mark.skipif(sys.platform != "win32", reason="the icon beside the clock is on Windows")
def test_closing_is_the_last_item_of_the_menu():
    from rd.tray import Tray
    entries = Tray(None, "stop").entries()
    assert entries[-1][1] == "stop" and entries[-1][0].startswith("إغلاق")
