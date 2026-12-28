# ======================================================================= #
#  Copyright (C) 2020 - 2026 Dominik Willner <dev.dw-0@proton.me>         #
#                                                                         #
#  This file is part of KIAUH - Klipper Installation And Update Helper    #
#  https://github.com/dw-0/kiauh                                          #
#                                                                         #
#  This file may be distributed under the terms of the GNU GPLv3 license  #
# ======================================================================= #

from subprocess import CalledProcessError
from unittest.mock import Mock

import pytest
from extensions import nginx_site


@pytest.fixture
def site(tmp_path, monkeypatch):
    obj = nginx_site.NginxSite()
    obj.site = tmp_path / "test"
    obj.default_port = 8090
    obj.metadata = {"display_name": "Test"}
    monkeypatch.setattr(nginx_site, "NGINX_SITES_ENABLED", tmp_path)
    monkeypatch.setattr(nginx_site, "NGINX_CONFD", tmp_path / "conf.d")
    return obj


def test_default_and_collision(site, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert site.select_port(None) == 8090
    (site.site.parent / "other").write_text("listen 8090;\nlisten [::]:8091 ssl;")
    assert site.select_port(None) == 8092
    monkeypatch.setattr("builtins.input", lambda _: "b")
    assert site.select_port(None) is None


@pytest.mark.parametrize("fail", [True, False])
def test_change_or_restore(site, monkeypatch, fail):
    original = "listen 8090;\nlisten [::]:8090;\nproxy_pass http://localhost:8090;"
    site.site.write_text(original)
    monkeypatch.setattr(site, "_write_site", site.site.write_text)
    monkeypatch.setattr("builtins.input", lambda _: "8100")
    command = Mock(side_effect=CalledProcessError(1, "nginx") if fail else None)
    monkeypatch.setattr(nginx_site, "run", command)
    site.change_listen_port()
    assert site.current_port() == (8090 if fail else 8100)
    assert site.site.read_text().endswith("localhost:8090;")
    assert command.call_count == (1 if fail else 2)
