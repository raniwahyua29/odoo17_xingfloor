/* @odoo-module */

import { ActivityService } from "../../../../../mail/static/src/core/web/activity_service";
import { patch } from "@web/core/utils/patch";

patch(ActivityService.prototype, {
    async reject(activity, attachmentIds = []) {
        await this.orm.call("mail.activity", "action_feedback_reject", [[activity.id]], {
            attachment_ids: attachmentIds,
            feedback: activity.feedback,
        });
        this.broadcastChannel?.postMessage({
            type: "RELOAD_CHATTER",
            payload: { id: activity.res_id, model: activity.res_model },
        });
    }
})