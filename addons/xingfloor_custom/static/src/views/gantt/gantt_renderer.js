/** @odoo-module **/

import { GanttRenderer } from "@web_gantt/gantt_renderer";
import { dateAddFixedOffset } from "@web_gantt/gantt_helpers";
import { patch } from "@web/core/utils/patch";
import { markup, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { session } from "@web/session";

patch(GanttRenderer.prototype, {
    setup() {
        this.viewState = useState({
            mode: 'overall',
        });
        this.constructor.ROW_SPAN = 110;
        super.setup();
    },

    onSwitchViewMode(mode) {
        if (this.viewState.mode !== mode) {
            this.viewState.mode = mode;

            this.constructor.ROW_SPAN = (mode === 'simplify') ? 40 : 110;

            if (this.computeDerivedParams) {
                this.computeDerivedParams();
            }
        }
    },

    getPill(record) {
        const pill = super.getPill(record);
        const { canEdit, disableDrag } = this.model.metaData;
        pill.disableDrag = disableDrag || !canEdit;
        return pill;
    },

    async dragPillDrop({ pill, cell, diff }) {
        const { rowId } = cell.dataset;
        const { dateStartField, dateStopField, scale, startDate } = this.model.metaData;
        const { cellTime, time } = scale;
        const { record } = this.pills[pill.dataset.pillId];

        const droppedColumnIndex = Number(cell.dataset.columnIndex);
        let recordStartColumnIndex;
        if (record[dateStartField] < startDate) {
            recordStartColumnIndex = 0;
        } else {
            const [startIndex] = this.computeColumnIndexes(
                record[dateStartField],
                record[dateStartField],
                this.dateGridColumns
            );
            recordStartColumnIndex = startIndex;
        }
        const realDiff = Number.isFinite(droppedColumnIndex)
            ? droppedColumnIndex - recordStartColumnIndex
            : diff;

        const start =
            realDiff &&
            dateAddFixedOffset(record[dateStartField], { [time]: cellTime * realDiff });
        const stop =
            realDiff &&
            dateAddFixedOffset(record[dateStopField], { [time]: cellTime * realDiff });
        const schedule = this.model.getSchedule({ rowId, start, stop });

        if (this.interaction.dragAction === "copy") {
            await this.model.copy(record.id, schedule, this.openPlanDialogCallback);
        } else {
            await this.model.reschedule(record.id, schedule, this.openPlanDialogCallback);
        }

        if (cell.classList.contains("o_gantt_group") && this.model.isClosed(rowId)) {
            this.model.toggleRow(rowId);
        }
    },

    enrichPill(pill) {
        const result = super.enrichPill(...arguments);
        const isBringTogether = !!pill.record.is_bring_together_subtask;
        result.isBringTogether = isBringTogether;
        if (isBringTogether) {
            result.className = `${result.className || ""} o_gantt_pill_bring_together`.trim();
        }
        const isPostpone = !!pill.record.is_postpone;
        result.isPostpone = isPostpone;
        if (isPostpone) {
            result.className = `${result.className || ""} o_gantt_pill_postponed`.trim();
        }

        const isManual = !!pill.record.is_manual_creation;
        if (isManual) {
            result.className = `${result.className || ""} o_gantt_pill_manual`.trim();
        }

        return result;
    },

    getPopoverProps(pill) {
        const { record } = pill;
        const displayName = record.display_name;
        const { canEdit, dateStartField, dateStopField } = this.model.metaData;
        const context = this.popoverTemplate
            ? { ...record }
            : {
                name: displayName,
                start: record[dateStartField].toFormat("f"),
                stop: record[dateStopField].toFormat("f"),
            };

        const isAdmin = record.is_admin;
        return {
            title: displayName,
            context,
            template: this.popoverTemplate,
            button: {
                text: isAdmin ? _t("Edit") : null,
                onClick: () =>
                    this.model.mutex.exec(
                        () => this.props.openDialog({ resId: record.id })
                    ),
            },
        };
    },

    getDisplayName(pill) {
        const { record } = pill;
        const currentMode = this.viewState ? this.viewState.mode : 'overall';
        const { dateStartField } = this.model.metaData;

        let referenceName = '';
        let title = '';
        let dateType = '';
        let salesperson = '';
        let installerName = '';
        let subtaskDriverName = '';
        let userName = '';
        let companyName = '';
        let contactPerson = '';
        let siteAddress = '';
        let sqftArea = '';
        let padlockNumber = '';
        let layingDirections = '';
        let productCode = '';
        let note = '';
        let houseType = '';
        let service = '';
        let protectionSheet = 'No';
        let isPostpone = 'No';
        let postponeReason = '';
        let planningDate = '';
        let helpers = '-';
        let instruction_ids_str = '';

        if (record.picking_id && record.picking_id.length) {
            referenceName = record.picking_id[1];
        } else if (record.task_id && record.task_id.length) {
            referenceName = record.task_id[1];
        } else if (record.sale_id && record.sale_id.length) {
            referenceName = record.sale_id[1];
        }
        if (record.subtask_id && record.subtask_id.length) {
            title = record.subtask_id[1];
        }
        if (record.salesperson_id && record.salesperson_id.length) {
            salesperson = record.salesperson_id[1];
        }
        if (record.subtask_user_installers_name) {
            installerName = record.subtask_user_installers_name;
        }
        if (record.subtask_id && record.subtask_id.length && record.subtask_driver_name) {
            subtaskDriverName = record.subtask_driver_name;
        } else if (record.subtask_id && record.subtask_id.length) {
            subtaskDriverName = "-";
        }
        if (record.user_id && record.user_id.length) {
            userName = record.user_id[1];
        }
        if (record.customer_id && record.customer_id.length) {
            companyName = record.customer_id[1];
        }
        if (record.contact) {
            contactPerson = record.contact;
        }
        if (record.site_address) {
            siteAddress = record.site_address;
        }
        if (record.sqft_area) {
            sqftArea = record.sqft_area;
        }
        if (record.padlock_no) {
            padlockNumber = record.padlock_no;
        }
        if (record.directions) {
            layingDirections = record.directions;
        }
        if (record.code) {
            productCode = record.code;
        }
        if (record.name) {
            note = record.name;
        }
        if (record.house_type) {
            houseType = record.house_type;
        }
        if (record.service_product_info) {
            service = record.service_product_info;
        }
        if (record.protection_sheet == 1) {
            protectionSheet = 'Yes';
        }
        if (record.is_postpone == 1) {
            isPostpone = 'Yes';
        }
        if (record.postpone_reason) {
            postponeReason = record.postpone_reason;
        }
        if (record.date_type == 'delivery') {
            planningDate = '<b>Delivery Date: </b>' + (record.datetime_str || '-');
            dateType = 'Delivery';
        } else if (record.date_type == 'leveling') {
            dateType = 'Leveling';
            planningDate = '<b>Leveling Date: </b>' + (record.datetime_str || '-');
        } else if (record.date_type == 'screeding') {
            dateType = 'Screeding';
            planningDate = '<b>Screeding Date: </b>' + (record.datetime_str || '-');
        } else if (record.date_type == 'dismantle') {
            dateType = 'Dismantle';
            planningDate = '<b>Dismantle Date: </b>' + (record.datetime_str || '-');
        } else if (record.date_type == 'installation') {
            dateType = 'Installation';
            planningDate = '<b>Installation Date: </b>' + (record.datetime_str || '-');
        } else {
            dateType = '-';
            planningDate = 'Date: -';
        }
        if (record.other_users_str) {
            helpers = record.other_users_str;
        }
        if (record.instruction_ids_str) {
            instruction_ids_str = record.instruction_ids_str.replace(/\n/g, '<br/>');
        }

        const currentUserId = session.uid;

        const postponeRow = record.is_postpone ? "\n<b>Postpone Reason:</b> " + postponeReason : "";
        const postponeRowSalesperson = record.is_postpone ? "\n<b>Postpone Reason:</b> " + "-" : "";

        const isRestricted = !record.is_admin &&
            record.is_salesperson &&
            record.salesperson_id &&
            record.salesperson_id.length &&
            record.salesperson_id[0] != currentUserId &&
            !record.is_installer &&
            !record.is_driver;

        if (record.is_manual_creation) {
            const message = (record.planning_message || '(No Message)').trim();
            const { dateStartField, dateStopField } = this.model.metaData;

            const formattedStartDate = record[dateStartField].toFormat("dd/MM/yyyy HH:mm");
            const formattedEndDate = record[dateStopField] ? record[dateStopField].toFormat("dd/MM/yyyy HH:mm") : '-';

            if (currentMode === 'simplify') {
                let simplifyHtml = `
                <div style="position: absolute; top: 0; bottom: 0; left: 0; right: 0; display: flex; align-items: center; padding: 0 12px; text-align: left; overflow: hidden;">
                    <div style="font-size: 13.5px; color: #212529; font-weight: 700; line-height: 1.2; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; word-break: break-word;">${message}</div>
                </div>`;
                return markup(simplifyHtml);
            }

            let manualHtml = `
                <div style="position: absolute; top: 0; bottom: 0; left: 0; right: 0; display: flex; flex-direction: column; padding: 12px 15px; text-align: left;">
                    
                    <div style="display: flex; align-items: center; margin-bottom: 8px; flex: 0 0 auto;">
                        <span class="manual_pill_title_tag">MANUAL</span>
                        <span style="font-size: 14px; font-weight: 800; color: #212529; letter-spacing: 0.5px;">PLANNING</span>
                    </div>

                    <div class="manual_pill_message_body">${message.replace(/\n/g, '<br/>')}</div>

                    <div class="manual_pill_date_container">
                        ${formattedStartDate} &rarr; ${formattedEndDate}
                    </div>

                </div>
            `;

            return markup(manualHtml);
        }

        let finalContent = "";
        let footerContent = "";

        if (currentMode === 'simplify') {
            if (isRestricted) {
                finalContent = "<b>Date Type:</b> -" +
                    "\n<b>Jobsite address:</b> -" +
                    "\n<b>House Type:</b> -" +
                    "\n<b>Installer:</b> -";
            } else {
                finalContent = "<b>Date Type:</b> " + (record.date_type || '-') +
                    "\n<b>Jobsite address:</b> " + (record.site_address || '-') +
                    "\n<b>House Type:</b> " + (record.house_type || '-') +
                    "\n<b>Installer:</b> " + (record.subtask_user_installers_name || '-');
            }
        } else {
            if (isRestricted) {
                finalContent = "<b>Reference:</b> -" +
                    "\n<b>Salesperson:</b> -" +
                    "\n<b>Driver:</b> -" +
                    "\n<b>Company:</b> -" +
                    "\n<b>Contact:</b> -" +
                    "\n<b>Address:</b> -" +
                    "\n<b>Sqft Area:</b> -" +
                    "\n<b>Padlock No:</b> -" +
                    "\n<b>Laying Directions:</b> -" +
                    "\n<b>Product Code:</b> -" +
                    "\n\n<b>Note:</b> -" +
                    "\n<b>House Type:</b> -" +
                    "\n<b>Service:</b> -" +
                    postponeRowSalesperson +
                    "\n" + planningDate +
                    "\n<b>Helpers:</b> -" +
                    "\n<b>Instruction:</b> -";
            } else {
                if (record.picking_id && record.picking_id.length) {
                    finalContent = "<b>Reference:</b> " + referenceName +
                        "\n<b>Salesperson:</b> " + salesperson +
                        "\n<b>Driver:</b> " + userName +
                        "\n<b>Company:</b> " + companyName +
                        "\n<b>Contact:</b> " + contactPerson +
                        "\n<b>Address:</b> " + siteAddress +
                        "\n<b>Sqft Area:</b> " + sqftArea +
                        "\n<b>Padlock No:</b> " + padlockNumber +
                        "\n<b>Laying Directions:</b> " + layingDirections +
                        "\n<b>Product Code:</b> " + productCode +
                        "\n<b>House Type:</b> " + houseType +
                        "\n<b>Service:</b> " + service +
                        postponeRow +
                        "\n" + planningDate +
                        "\n<b>Helpers:</b> " + helpers +
                        "\n<b>Instruction:</b> " + instruction_ids_str;
                } else if (record.task_id && record.task_id.length) {
                    finalContent = "<b>Reference:</b> " + referenceName +
                        "\n<b>Title:</b> " + title +
                        "\n<b>Date Type:</b> " + dateType +
                        "\n<b>Salesperson:</b> " + salesperson +
                        "\n<b>Company:</b> " + companyName +
                        "\n<b>Contact:</b> " + contactPerson +
                        "\n<b>Address:</b> " + siteAddress +
                        "\n<b>Sqft Area:</b> " + sqftArea +
                        "\n<b>Padlock No:</b> " + padlockNumber +
                        "\n<b>Laying Directions:</b> " + layingDirections +
                        "\n<b>Product Code:</b> " + productCode +
                        "\n\n<b>Note:</b> " + note +
                        "\n<b>House Type:</b> " + houseType +
                        "\n<b>Service:</b> " + service +
                        postponeRow +
                        "\n" + planningDate +
                        "\n<b>Instruction:</b> " + instruction_ids_str;
                    footerContent = "<b style='font-size: 14px;'>Driver: " + subtaskDriverName + "<br/>Installer: " + installerName + "</b>";
                } else if (record.sale_id && record.sale_id.length) {
                    finalContent = "<b>Reference:</b> " + referenceName +
                        "\n<b>Salesperson:</b> " + salesperson +
                        "\n<b>Company:</b> " + companyName +
                        "\n<b>Contact:</b> " + contactPerson +
                        "\n<b>Address:</b> " + siteAddress +
                        "\n<b>Sqft Area:</b> " + sqftArea +
                        "\n<b>Padlock No:</b> " + padlockNumber +
                        "\n<b>Laying Directions:</b> " + layingDirections +
                        "\n<b>Product Code:</b> " + productCode +
                        "\n\n<b>Note:</b> " + note +
                        "\n<b>House Type:</b> " + houseType +
                        "\n<b>Service:</b> " + service +
                        "\n" + planningDate +
                        "\n<b>Instruction:</b> " + instruction_ids_str;
                }
            }
        }
        const finalHtml = finalContent.replace(/\n/g, '<br/>');

        let verticalAlign = (currentMode === 'simplify') ? 'justify-content: center;' : 'justify-content: flex-start;';
        let dynamicPadding = (currentMode === 'simplify') ? 'padding: 5px 12px;' : 'padding: 18px 10px 18px 12px;';

        let htmlString = `<div style="position: absolute; top: 0; bottom: 0; left: 0; right: 0; display: flex; flex-direction: column; ${verticalAlign} text-align: left; line-height: 1.5;">`;

        let scrollAreaStyle = (currentMode === 'simplify')
            ? `overflow: hidden; word-break: break-word; ${dynamicPadding}`
            : `flex: 1 1 auto; overflow-y: auto; overflow-x: hidden; word-break: break-word; ${dynamicPadding}`;

        htmlString += `<div class="o_gantt_pill_scroll_area" style="${scrollAreaStyle}">${finalHtml}</div>`;

        if (footerContent !== "" && currentMode === 'overall') {
            htmlString += `<div style="flex: 0 0 auto; margin-top: 5px; padding: 10px 12px; border-top: 1px dashed rgba(255,255,255,0.2);">${footerContent}</div>`;
        }

        htmlString += `</div>`;

        return markup(htmlString);
    }
});