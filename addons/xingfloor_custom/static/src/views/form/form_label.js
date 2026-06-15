/**@odoo-module */


import { fieldVisualFeedback } from "@web/views/fields/field";
import { FormLabel } from "@web/views/form/form_label";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(FormLabel.prototype, {
    get className() {
        const { invalid, empty, readonly } = fieldVisualFeedback(
            this.props.fieldInfo.field,
            this.props.record,
            this.props.fieldName,
            this.props.fieldInfo,
        );
        const classes = this.props.className ? [this.props.className] : [];
        if (invalid) {
            classes.push("o_field_invalid");
        }
        if (empty) {
            classes.push("o_form_label_empty");
        }
        if (readonly && !this.props.notMuttedLabel) {
            classes.push("o_form_label_readonly");
        }

        const is_floor_uneven = this.props?.record?.data?.is_floor_uneven;
        if (this.props.fieldName === 'is_floor_uneven' && is_floor_uneven) {
            classes.push("text-danger");
        }
        return classes.join(" ");
    }
});