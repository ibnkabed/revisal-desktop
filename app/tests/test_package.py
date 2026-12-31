import pytest

from rd import package
from rd.errors import UserError


def test_this_copy_is_not_from_the_store():
    assert package.installed() is False


def test_windows_refusing_the_start_is_said_and_not_kept(service):
    service.autostart = lambda on: False
    with pytest.raises(UserError):
        service.do_settings({"autostart": True})
    assert service.store.settings["autostart"] is False
    service.do_settings({"autostart": False})
