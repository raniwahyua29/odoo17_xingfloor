/** @odoo-module **/

import { registry } from "@web/core/registry";

// remove the menus under account

registry.category("user_menuitems").remove("odoo_account");
registry.category("user_menuitems").remove("documentation");
registry.category("user_menuitems").remove("support");