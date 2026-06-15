function onCommentIconClick(ev, lastComment) {
        ev.stopPropagation();
    try {
        ev.preventDefault();

        const $icon = $(ev.currentTarget);

        $(".o_comment_icon").popover("dispose");

        $icon.popover({
            title: "Last Comment",
            content: (lastComment || "No comment available").replace(/\n/g, "<br>"),
            trigger: "manual",
            placement: "left",
            html: true,
        });

        $icon.popover("show");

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
        console.error("Error in onCommentIconClick:", error);
    }
}

function openKanbanWizard(event, test) {
        event.stopPropagation();
    try {
        const recordId = test;
        
        var action = {
            type: 'ir.actions.act_window',
            name: 'Send Message',
            res_model: 'xf.send.message.wizard',
            views: [[false, 'form']],
            target: 'new',
            context: {
                'active_id': recordId
            }
        };

        // Get the action manager service and execute the action
        const actionManager = owl.Component.env.services.action;
        actionManager.doAction(action);

    } catch (error) {
        console.error("Error in openKanbanWizard:", error);
    }
}


window.onCommentIconClick = onCommentIconClick;

