# ======================================================================= #
#  Copyright (C) 2020 - 2026 Dominik Willner <dev.dw-0@proton.me>         #
#                                                                         #
#  This file is part of KIAUH - Klipper Installation And Update Helper    #
#  https://github.com/dw-0/kiauh                                          #
#                                                                         #
#  This file may be distributed under the terms of the GNU GPLv3 license  #
# ======================================================================= #

from __future__ import annotations

import json
from pathlib import Path

from components.webui_client.base_data import BaseWebClient, WebClientType
from components.webui_client.fluidd_data import FluiddConfigWeb
from components.webui_client.mainsail_data import MainsailConfigWeb
from components.webui_client.services.web_client_setup_service import (
    WebClientSetupService,
)
from core.constants import NGINX_SITES_AVAILABLE
from core.logger import Logger
from extensions.base_extension import BaseExtension
from extensions.nginx_site import NginxSite
from utils.input_utils import get_confirm
from utils.sys_utils import cmd_sysctl_service


class WebEdition(NginxSite, BaseExtension):
    family: WebClientType

    def __init__(self, metadata: dict):
        super().__init__(metadata)
        url = metadata["repo"]
        name = url.split("/")[-1]
        root = Path.home() / name
        self.site = NGINX_SITES_AVAILABLE / name
        self.client = BaseWebClient(
            client=self.family,
            name=name,
            display_name=metadata["display_name"],
            client_dir=root,
            config_file=root / "config.json",
            repo_path="/".join(url.split("/")[-2:]),
            download_url=f"{url}/releases/latest/download/{self.family.value}.zip",
            nginx_config=self.site,
            nginx_access_log=Path(f"/var/log/nginx/{name}-access.log"),
            nginx_error_log=Path(f"/var/log/nginx/{name}-error.log"),
            client_config=MainsailConfigWeb()
            if self.family == WebClientType.MAINSAIL
            else FluiddConfigWeb(),
        )

    def _service(self) -> WebClientSetupService:
        return WebClientSetupService(self.family.value, edition=self.client)

    def _check_root(self) -> bool:
        root = self.client.client_dir
        if not root.is_symlink():
            if not root.exists():
                return True
            try:
                info = json.loads((root / "release_info.json").read_text())
                if isinstance(info, dict) and (
                    f"{info.get('project_owner')}/{info.get('project_name')}"
                    == self.client.repo_path
                ):
                    return True
            except (OSError, ValueError):
                pass
        Logger.print_error(f"Refusing to modify an unrecognized web root: {root}")
        return False

    def install_extension(self, **kwargs) -> None:
        if not self._check_root():
            return
        try:
            port = self.select_port(self.current_port())
            if port is not None:
                self._service().install(port=port)
        except (OSError, ValueError) as exc:
            Logger.print_error(str(exc))

    def remove_extension(self, **kwargs) -> None:
        if self._check_root() and get_confirm(
            f"Remove {self.client.display_name}, its nginx site and update entry?",
            default_choice=False,
            allow_go_back=True,
        ):
            if self._service().remove(remove_client=True):
                cmd_sysctl_service("nginx", "restart")
