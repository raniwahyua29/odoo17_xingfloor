/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { HomeMenu } from "@web_enterprise/webclient/home_menu/home_menu";
import { isMacOS } from "@web/core/browser/feature_detection";
import {
    Component
} from "@odoo/owl";

class FooterComponent extends Component {
    setup() {
        this.controlKey = isMacOS() ? "COMMAND" : "CONTROL";
    }
}
FooterComponent.template = "web_enterprise.HomeMenu.CommandPalette.Footer";
FooterComponent.props = {
    //prop added by the command palette
    switchNamespace: { type: Function, optional: true },
};

patch(HomeMenu.prototype, {
    _onSearchClick() {
        const onClose = () => {
            this._focusInput();
        };
        const searchValue = "/";
        this.command.openMainPalette({ searchValue, FooterComponent }, onClose);
    }
});