/** @odoo-module **/
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component, useEffect, xml } from "@odoo/owl";

export class TabRedDotWidget extends Component {
    static template = xml`<span class="d-none o_tab_red_dot_widget"/>`;

    static props = {
        ...standardFieldProps,
        tabName: { type: String, optional: true },
    };

    setup() {
        useEffect(() => {
            const targetTabName = this.props.tabName;
            if (!targetTabName) return;

            const tabNode = document.querySelector(`.nav-link[name='${targetTabName}']`);
            if (!tabNode) return;

            const isActive = this.props.record.data[this.props.name];

            if (isActive) {
                tabNode.classList.add('custom-red-dot-active');
            } else {
                tabNode.classList.remove('custom-red-dot-active');
            }

            return () => {
                tabNode.classList.remove('custom-red-dot-active');
            };
        });
    }
}

export const tabRedDotField = {
    component: TabRedDotWidget,
    supportedTypes: ["boolean"],
    extractProps: ({ options }) => ({
        tabName: options.tab_name,
    }),
};

registry.category("fields").add("tab_red_dot", tabRedDotField);