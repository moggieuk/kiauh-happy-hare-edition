# ======================================================================= #
#  Copyright (C) 2020 - 2026 Dominik Willner <dev.dw-0@proton.me>         #
#                                                                         #
#  This file is part of KIAUH - Klipper Installation And Update Helper    #
#  https://github.com/dw-0/kiauh                                          #
#                                                                         #
#  This file may be distributed under the terms of the GNU GPLv3 license  #
# ======================================================================= #

from components.webui_client.base_data import WebClientType
from extensions import web_edition


class MainsailHappyHareExtension(web_edition.WebEdition):
    family = WebClientType.MAINSAIL
    default_port = 82
