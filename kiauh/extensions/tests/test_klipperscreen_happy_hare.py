# ======================================================================= #
#  Copyright (C) 2020 - 2026 Dominik Willner <dev.dw-0@proton.me>         #
#                                                                         #
#  This file is part of KIAUH - Klipper Installation And Update Helper    #
#  https://github.com/dw-0/kiauh                                          #
#                                                                         #
#  This file may be distributed under the terms of the GNU GPLv3 license  #
# ======================================================================= #

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from extensions.extensions_menu import ExtensionsMenu

from kiauh.extensions.klipperscreen_happy_hare import edition


@pytest.fixture
def setup_screen(tmp_path, monkeypatch):
    active = tmp_path / "KlipperScreen"
    active.mkdir()
    (active / "screen.py").touch()
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/python").touch()
    monkeypatch.setattr(edition, "KLIPPERSCREEN_DIR", active)
    monkeypatch.setattr(edition, "KLIPPERSCREEN_ENV_DIR", tmp_path)
    ext = ExtensionsMenu().extensions["21"]
    source = ext.fork / "happy_hare"
    source.mkdir(parents=True)
    (source / "moonraker_update.txt").write_text(
        f"[update_manager KlipperScreen]\npath: ~/KlipperScreen\norigin: {ext.repo}\n"
    )
    printers = []
    for n in (1, 2):
        cfg = tmp_path / str(n) / "moonraker.conf"
        cfg.parent.mkdir()
        cfg.write_text(
            ("[update_manager KlipperScreen]\norigin: original\n" if n == 1 else "")
            + "[server]\n"
        )
        printers.append(SimpleNamespace(cfg_file=cfg))
    monkeypatch.setattr(edition, "get_instances", lambda cls: printers)
    monkeypatch.setattr(edition, "BackupService", Mock())
    monkeypatch.setattr(edition, "get_confirm", Mock(return_value=True))
    monkeypatch.setattr(edition, "get_number_input", Mock(return_value=9))
    monkeypatch.setattr(ext, "_prepare_checkout", Mock())
    monkeypatch.setattr(ext, "_restart", Mock())
    monkeypatch.setattr(ext, "_generate_menus", Mock(return_value="menus"))
    return ext, printers


def test_switch_and_restore(setup_screen):
    ext, printers = setup_screen
    ext.install_extension()
    ext._generate_menus.assert_called_once_with(9)
    assert ext.active.resolve() == ext.fork
    assert (ext.stock / "screen.py").exists()
    for mr in printers:
        text = mr.cfg_file.read_text()
        assert text.count("[update_manager KlipperScreen]") == 1
        assert ext.repo in text and str(ext.fork) in text
        assert "origin: original" not in text
        mr.cfg_file.write_text(text.replace("[server]", "[server]\nport: 7125"))
    ext.remove_extension()
    assert not ext.active.is_symlink()
    assert (ext.active / "screen.py").exists()
    assert ext.fork.is_dir()
    assert (
        printers[0].cfg_file.read_text()
        == "[update_manager KlipperScreen]\norigin: original\n[server]\nport: 7125\n"
    )
    assert printers[1].cfg_file.read_text().strip() == "[server]\nport: 7125"


def test_failure_rolls_back(setup_screen):
    ext, printers = setup_screen
    ext._restart.side_effect = [OSError("failed"), None]
    ext.install_extension()
    assert not ext.active.is_symlink()
    assert not ext.stock.exists()
    for mr in printers:
        assert ext.repo not in mr.cfg_file.read_text()
        assert not (mr.cfg_file.parent / "mmu_klipperscreen.conf").exists()


def test_existing_backup_blocks_switch(setup_screen):
    ext, _ = setup_screen
    ext.stock.mkdir()
    ext.install_extension()
    ext._prepare_checkout.assert_not_called()
