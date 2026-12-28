# ======================================================================= #
#  Copyright (C) 2020 - 2026 Dominik Willner <dev.dw-0@proton.me>         #
#                                                                         #
#  This file is part of KIAUH - Klipper Installation And Update Helper    #
#  https://github.com/dw-0/kiauh                                          #
#                                                                         #
#  This file may be distributed under the terms of the GNU GPLv3 license  #
# ======================================================================= #

from unittest.mock import Mock

from extensions.extensions_menu import ExtensionsMenu, ExtensionSubmenu


def test_mainsail_happy_hare(tmp_path, monkeypatch):
    ext = ExtensionsMenu().extensions["19"]
    client = ext._service().client
    name = "mainsail-happy-hare-edition"
    assert client.repo_path == f"moggieuk/{name}"
    assert (
        client.download_url
        == f"https://github.com/moggieuk/{name}/releases/latest/download/mainsail.zip"
    )
    assert client.client_dir.name == ext.site.name == name
    assert client.config_file.parent == client.client_dir
    assert ExtensionSubmenu(ext).options["3"].method == ext.change_listen_port
    service = Mock()
    monkeypatch.setattr(ext, "_service", lambda: service)
    monkeypatch.setattr("builtins.input", lambda _: "")
    client.client_dir = tmp_path / name
    ext.site = tmp_path / "site"
    ext.install_extension()
    service.install.assert_called_once_with(port=82)
    client.client_dir.mkdir()
    ext.install_extension()
    assert service.install.call_count == 1
