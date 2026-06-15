/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { Chatter } from '@mail/core/web/chatter';

patch(Chatter.prototype, {
    get showActivities() {
        return true;
    },
});
