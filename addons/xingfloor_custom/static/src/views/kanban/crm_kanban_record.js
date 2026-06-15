/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { registry } from "@web/core/registry";
import { jsonrpc } from '@web/core/network/rpc_service';

function onCrmCommentIconClick(ev, lastComment, leadId) {
    ev.stopPropagation();
    try {
        ev.preventDefault();

        const $icon = $(ev.currentTarget);

        $(".o_comment_icon").popover("dispose");

        jsonrpc('/web/dataset/call_kw', {
            model: 'crm.lead',
            method: 'reset_comment_flag',
            args: [leadId],
            kwargs: {},
        }).then(result => {
             $icon.find('i.o_comment_icon')
                    .removeClass('text-warning')
                    .addClass('text-success');
        });

        let content = lastComment || "No comment available";
        if (typeof content === "string") {
            content = content.replace(/(.{100,}?)(\s|$)/g, "$1<br>");
            content = content.replace(/<br\s*\/?>/g, '<br style="line-height:1.2; margin:0; padding:0;">');
        }

        content = `
            <div style="
                display: inline-block;
                max-width: 90vw;
                font-size: 13px;
                overflow-y: auto;
                max-height: 300px;

                word-break: break-all; 
                overflow-wrap: anywhere;
                white-space: normal;
            ">
                ${content}
            </div>`;

        $icon.popover({
            title: "Last Comment",
            content: content,
            trigger: "manual",
            placement: "bottom",
            html: true,
            container: 'body',
        });

        $icon.popover("show");

        setTimeout(() => {
            $('.popover').css({
                'max-width': '90vw',
                'max-height': '300px',
                'overflow-y': 'auto',
                'word-wrap': 'break-word',
                'white-space': 'normal',
                'overflow-wrap': 'anywhere',
                'word-break': 'break-all',
                'font-size': '13px',
                'margin-top': '8px',
                'pointer-events': 'auto',
            });
        }, 10);

        const closePopover = () => {
            $icon.popover("dispose");
        };

        $(document).on("click.popover", function (e) {
            if (!$(e.target).closest(".o_comment_icon, .popover").length) {
                closePopover();
                $(document).off("click.popover");
            }
        });

        $icon.add(".popover").on("mouseleave", closePopover);

    } catch (error) {
        console.error("Error in onCrmCommentIconClick:", error);
    }
}

function openCrmKanbanWizard(event, recordId) {
    event.stopPropagation();
    try {
        const action = {
            type: 'ir.actions.act_window',
            name: 'Send Message',
            res_model: 'xf.crm.send.message.wizard',
            views: [[false, 'form']],
            target: 'new',
            context: {
                active_id: parseInt(recordId),
                active_model: 'crm.lead',
            },
        };

        const actionManager = owl.Component.env.services.action;
        actionManager.doAction(action);

    } catch (error) {
        console.error("Error in openCrmKanbanWizard:", error);
    }
}

window.onCrmCommentIconClick = onCrmCommentIconClick;
window.openCrmKanbanWizard = openCrmKanbanWizard;   