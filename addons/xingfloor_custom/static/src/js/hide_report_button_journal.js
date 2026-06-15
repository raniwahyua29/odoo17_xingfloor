/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { ListController } from "@web/views/list/list_controller";
import { onWillStart } from "@odoo/owl";

const HIDDEN_REPORT_NAMES_FOR_ENTRY = [
    "account.report_invoice_with_payments",           // Invoices/Faktur
    "account.report_invoice",                         // Invoices without Payment
    "sale_timesheet.report_timesheet_account_move",   // Timesheets
    "xingfloor_custom.report_invoice_without_rebate", // Invoices without Rebate
    "xingfloor_custom.report_invoices_used_qty",      // Invoices Used Qty
    "xingfloor_custom.report_invoices_rental_deposit",      // Invoices Rental Deposit
];


const JOURNAL_ENTRY_REPORT = "xingfloor_custom.report_journal_entry_document";

const reportNameCache = {};

patch(FormController.prototype, {
    setup() {
        super.setup();
        
        onWillStart(async () => {
            if (this.props.resModel === "account.move") {
                await this.loadReportNames();
            }
        });
    },

    async loadReportNames() {
        try {
            const reports = await this.env.services.orm.call(
                "ir.actions.report",
                "search_read",
                [
                    [["model", "=", "account.move"], ["binding_type", "=", "report"]],
                    ["id", "report_name"]
                ]
            );

            reports.forEach(report => {
                reportNameCache[report.id] = report.report_name;
            });
        } catch (error) {
            console.error("Error loading report names:", error);
        }
    },

    get actionMenuItems() {
        const items = super.actionMenuItems;

        if (this.props.resModel !== "account.move" || !items.print) {
            return items;
        }

        const moveType = this.model.root.data?.move_type;

        items.print = items.print.filter(item => {
            const reportName = reportNameCache[item.id];
            
            if (moveType === "entry" && HIDDEN_REPORT_NAMES_FOR_ENTRY.includes(reportName)) {
                return false;
            }
            
            if (reportName === JOURNAL_ENTRY_REPORT && moveType !== "entry") {
                return false;
            }

            return true;
        });

        return items;
    }
});

patch(ListController.prototype, {
    setup() {
        super.setup();
        
        onWillStart(async () => {
            if (this.props.resModel === "account.move") {
                await this.loadReportNames();
            }
        });
    },

    async loadReportNames() {
        try {
            const reports = await this.env.services.orm.call(
                "ir.actions.report",
                "search_read",
                [
                    [["model", "=", "account.move"], ["binding_type", "=", "report"]],
                    ["id", "report_name"]
                ]
            );

            reports.forEach(report => {
                reportNameCache[report.id] = report.report_name;
            });
        } catch (error) {
            console.error("Error loading report names:", error);
        }
    },

    get actionMenuItems() {
        const items = super.actionMenuItems;

        if (this.props.resModel !== "account.move" || !items.print) {
            return items;
        }

        const selected = this.model.root.selection || [];
        if (!selected.length) return items;

        const allEntry = selected.every(rec => rec.data?.move_type === "entry");
        const hasNonEntry = selected.some(rec => rec.data?.move_type !== "entry");

        items.print = items.print.filter(item => {
            const reportName = reportNameCache[item.id];
            
            if (allEntry && HIDDEN_REPORT_NAMES_FOR_ENTRY.includes(reportName)) {
                return false;
            }
            
            if (reportName === JOURNAL_ENTRY_REPORT && hasNonEntry) {
                return false;
            }

            return true;
        });

        return items;
    }
});