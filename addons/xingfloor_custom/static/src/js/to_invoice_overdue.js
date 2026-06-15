/** @odoo-module **/

import { ListRenderer } from "@web/views/list/list_renderer";
import { patch } from "@web/core/utils/patch";
import { onMounted, onPatched } from "@odoo/owl";

patch(ListRenderer.prototype, {
    setup() {
        super.setup();
        const applyOverdueClass = () => {
            const rows = document.querySelectorAll('.o_data_row');
            rows.forEach(row => {
                const dataId = row.getAttribute('data-id');
                const record = this.props.list.records.find(
                    r => r.id === dataId
                );
                if (record && record.data.is_to_invoice_overdue) {
                    row.classList.add('o_to_invoice_overdue');
                } else if (record) {
                    row.classList.remove('o_to_invoice_overdue');
                }
            });
        };
        onMounted(applyOverdueClass);
        onPatched(applyOverdueClass);
    }
});