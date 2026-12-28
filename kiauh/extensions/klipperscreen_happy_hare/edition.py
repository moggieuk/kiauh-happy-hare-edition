# ======================================================================= #
#  Copyright (C) 2020 - 2026 Dominik Willner <dev.dw-0@proton.me>         #
#                                                                         #
#  This file is part of KIAUH - Klipper Installation And Update Helper    #
#  https://github.com/dw-0/kiauh                                          #
#                                                                         #
#  This file may be distributed under the terms of the GNU GPLv3 license  #
# ======================================================================= #

from __future__ import annotations

import re
from pathlib import Path
from subprocess import CalledProcessError, run
from tempfile import TemporaryDirectory

from components.klipperscreen import KLIPPERSCREEN_DIR, KLIPPERSCREEN_ENV_DIR
from components.moonraker.moonraker import Moonraker
from core.instance_manager.instance_manager import InstanceManager
from core.logger import Logger
from core.services.backup_service import BackupService
from extensions.base_extension import BaseExtension
from utils.git_utils import GitException, git_clone_wrapper
from utils.input_utils import get_confirm, get_number_input
from utils.instance_utils import get_instances
from utils.sys_utils import cmd_sysctl_service

SECTION = re.compile(
    r"^[ \t]*\[update_manager[ \t]+KlipperScreen(?:-happy_hare)?\].*?(?=^[ \t]*\[|\Z)",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)
INCLUDE = "[include mmu_klipperscreen.conf]\n"
ERRORS = (GitException, CalledProcessError, OSError, ValueError)


def replace_updater(text: str, replacement: str) -> str:
    matches = list(SECTION.finditer(text))
    if len(matches) > 1:
        raise ValueError(
            "Multiple KlipperScreen update entries found. Resolve them before switching."
        )
    if matches:
        return SECTION.sub(lambda _: replacement, text)
    return replacement + "\n" + text if replacement else text


class KlipperScreenHappyHareExtension(BaseExtension):
    def __init__(self, metadata: dict):
        super().__init__(metadata)
        self.active = KLIPPERSCREEN_DIR
        self.stock = self.active.with_name("KlipperScreen.orig")
        self.fork = self.active.with_name("KlipperScreen-Happy-Hare-Edition")
        self.repo = metadata["repo"] + ".git"

    def install_extension(self, **kwargs) -> None:
        self._switch(False)

    def remove_extension(self, **kwargs) -> None:
        self._switch(True)

    def _switch(self, restore: bool) -> None:
        try:
            instances = [mr for mr in get_instances(Moonraker) if mr.cfg_file.is_file()]
            if not instances:
                raise ValueError("No Moonraker configuration found.")
            if restore:
                if (
                    not self.active.is_symlink()
                    or self.active.resolve() != self.fork
                    or not self.stock.is_dir()
                ):
                    raise ValueError("No KIAUH-managed KlipperScreen switch found.")
                gates = None
            else:
                if (
                    self.active.is_symlink()
                    or self.stock.exists()
                    or self.stock.is_symlink()
                ):
                    raise ValueError(
                        "An existing link or KlipperScreen.orig prevents a safe switch."
                    )
                if (
                    not (self.active / "screen.py").is_file()
                    or not (KLIPPERSCREEN_ENV_DIR / "bin/python").is_file()
                ):
                    raise ValueError(
                        "Install and configure standard KlipperScreen first."
                    )
                gates = get_number_input(
                    "Number of MMU gates", min_value=1, default=12, allow_go_back=True
                )
                if gates is None:
                    return
            action = (
                "Restore standard KlipperScreen"
                if restore
                else "Activate Happy Hare Edition"
            )
            if not get_confirm(
                f"{action} and restart KlipperScreen and all Moonraker instances?",
                default_choice=False,
                allow_go_back=True,
            ):
                return
            if not restore:
                self._prepare_checkout()
            BackupService().backup_printer_config_dir()
            self._activate(instances, gates)
            Logger.print_ok("KlipperScreen switch complete.")
        except ERRORS as exc:
            Logger.print_error(f"KlipperScreen switch failed: {exc}")

    def _prepare_checkout(self) -> None:
        if self.fork.is_symlink():
            raise ValueError(f"Unexpected symlink at {self.fork}")
        if not self.fork.exists():
            git_clone_wrapper(self.repo, self.fork)
        origin = run(
            ["git", "remote", "get-url", "origin"],
            cwd=self.fork,
            text=True,
            capture_output=True,
            check=True,
        ).stdout.strip()
        if origin != self.repo or not (self.fork / ".git").is_dir():
            raise ValueError(f"Unexpected checkout at {self.fork}")

    def _activate(self, instances: list[Moonraker], gates: int | None) -> None:
        # Record only the original updater, so subsequent printer changes survive removal.
        changes: dict[Path, str | None] = {}
        for mr in instances:
            cfg = mr.cfg_file
            saved = cfg.with_name(".kiauh-klipperscreen-original")
            text = cfg.read_text()
            screen = cfg.parent / "KlipperScreen.conf"
            menu = cfg.parent / "mmu_klipperscreen.conf"
            settings = screen.read_text() if screen.exists() else ""
            if gates is not None:
                if saved.exists() or menu.exists() or INCLUDE.strip() in settings:
                    raise ValueError(
                        f"Existing Happy Hare configuration in {cfg.parent}"
                    )
                original = SECTION.search(text)
                changes[saved] = original.group() if original else ""
                updater = (
                    (self.fork / "happy_hare/moonraker_update.txt")
                    .read_text()
                    .lstrip()
                    .replace("~/KlipperScreen", str(self.fork))
                )
                if (
                    self.repo not in updater
                    or str(self.fork) not in updater
                    or not SECTION.match(updater)
                ):
                    raise ValueError("Unexpected KlipperScreen update template")
                changes[cfg] = replace_updater(text, updater)
                changes[screen] = INCLUDE + settings
            else:
                current = SECTION.search(text)
                if not current or self.repo not in current.group():
                    raise ValueError(f"KlipperScreen updater changed in {cfg}")
                changes[cfg] = replace_updater(text, saved.read_text())
                changes[saved] = None
                changes[screen] = settings.replace(INCLUDE, "", 1) or None
            changes[menu] = None

        before = {}
        for path in changes:
            if path.is_symlink():
                raise ValueError(f"Cannot safely switch linked config {path}")
            before[path] = path.read_text() if path.exists() else None

        if gates is None:
            self.active.unlink()
        else:
            self.active.rename(self.stock)
        try:
            if gates is None:
                self.stock.rename(self.active)
            else:
                self.active.symlink_to(self.fork, target_is_directory=True)
                menus = self._generate_menus(gates)
                for path in changes:
                    if path.name == "mmu_klipperscreen.conf":
                        changes[path] = menus
            self._write(changes)
            self._restart(instances)
        except (Exception, KeyboardInterrupt):
            if gates is None:
                if self.active.exists():
                    self.active.rename(self.stock)
                self.active.symlink_to(self.fork, target_is_directory=True)
            else:
                if self.active.is_symlink():
                    self.active.unlink()
                self.stock.rename(self.active)
            self._write(before)
            self._restart(instances)
            raise

    def _generate_menus(self, gates: int) -> str:
        # Stage the fork's menu generation without letting its single-printer
        # updater rewrite a live moonraker.conf or restart the wrong instance.
        with TemporaryDirectory() as tmp:
            run(
                ["bash", "install_ks.sh", "-z", "-c", tmp, "-g", str(gates)],
                cwd=self.fork / "happy_hare",
                check=True,
            )
            return (Path(tmp) / "mmu_klipperscreen.conf").read_text()

    @staticmethod
    def _write(changes: dict[Path, str | None]) -> None:
        for path, content in changes.items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(content)

    @staticmethod
    def _restart(instances: list[Moonraker]) -> None:
        cmd_sysctl_service("KlipperScreen", "restart")
        InstanceManager.restart_all(instances)
