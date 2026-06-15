/** @odoo-module **/

import { Dialog } from "@web/core/dialog/dialog";
import { patch } from "@web/core/utils/patch";

patch(Dialog.prototype, {
    template: "xingfloor_custom.Dialog",
    setup() {
        console.log('SETUPPPPPPPP CUSTOMMMMMMMMMMmm');
        super.setup();
        const hideButton = this.isHideCloseButton;
        console.log('hideButton: ', hideButton, '=============');

    },

    get isHideCloseButton() {
        return this.props?.actionProps?.resModel === 'xf.assign.schedule.wizard' || this.props?.actionProps?.resModel === 'xf.lend.soft.reservation.wizard';
    },
});