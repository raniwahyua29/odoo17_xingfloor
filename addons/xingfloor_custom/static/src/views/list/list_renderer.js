/** @odoo-module **/

import { ListRenderer } from "@web/views/list/list_renderer";
import { patch } from "@web/core/utils/patch";
import {
    onMounted,
    useExternalListener,
} from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();
        onMounted(() => {
            this.xfAddColumnDefaultWidth()
        })

        useExternalListener(window, "resize", () => {
            this.xfAddColumnDefaultWidth()
        });
    },

    xfAddColumnDefaultWidth() {
        const table = this.tableRef.el;
        const headers = [...table.querySelectorAll("thead th")];

        headers.forEach((th) => {
            const dataToolTipInfo = th.getAttribute("data-tooltip-info");
            const dataToolTipInfoObject = dataToolTipInfo ? JSON.parse(dataToolTipInfo) : null;
            const dataToolTipContext = dataToolTipInfoObject?.field?.context;

            // Convert context string to object if it's a string
            let contextObj = dataToolTipContext;
            if (dataToolTipContext && typeof dataToolTipContext === 'string') {
                try {
                    contextObj = JSON.parse(dataToolTipContext.replace(/'/g, '"'));
                } catch (e) {
                    console.error("Failed to parse context:", e);
                }
            }

            if (contextObj?.xf_width) {
                th.style.maxWidth = contextObj.xf_width;
                th.style.width = contextObj.xf_width;
            }
        })
        table.classList.remove("o_list_computing_widths");
    },
});