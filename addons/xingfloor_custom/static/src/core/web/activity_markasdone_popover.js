/* @odoo-module */

import { ActivityMarkAsDone } from "../../../../../mail/static/src/core/web/activity_markasdone_popover";
import { patch } from "@web/core/utils/patch";

patch(ActivityMarkAsDone.prototype, {
    setup() {
        super.setup();
    },

    async onClickReject() {
        const { res_id, res_model } = this.props.activity;
        const thread = this.threadService.getThread(res_model, res_id);
        await this.env.services['mail.activity'].reject(this.props.activity);
        if (this.props.reload) {
            this.props.reload(thread, ['activities']);
        }
        await this.threadService.fetchNewMessages(thread);
    },

    async onClickDone() {
        const activityId = this.props.activity.id
        const resId = this.props.activity.res_id
        const resModel = this.props.activity.res_model

        const MESSAGES = {
            lowPricelist: "This action will also done Credit Limit activity. Do you want to continue?",
            creditLimit: "This action will also done Less Pricelist activity. Do you want to continue?",
            both: "This action will also done Less Pricelist and Credit Limit activities. Do you want to continue?",
        }
        console.log('props: ', this.props, '==================')
        console.log('resModel: ', resModel, '==================')
        console.log('resId: ', resId, '==================')
        if (resModel === 'sale.order' && resId) {
            await fetch(`/api/check_sale_order_activity/${resId}`, {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json',
                },
            })
                .then(response => response.json())
                .then(async (result) => {
                    if (result.data) {
                        const confirmation = confirm(MESSAGES.both);

                        if (!confirmation) {
                            return
                        }
                    }

                    super.onClickDone()
                })
                .catch(error => {
                    console.error('Error fetching data:', error);
                });
        }

        if (resModel && resId) {
            await fetch(`/api/mark_as_done_activities/${resId}/${resModel}`, {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json',
                },
            })
                .then(response => response.json())
                .then(async (result) => {
                    if (result.data) {
                        super.onClickDone()
                    }

                })
                .catch(error => {
                    console.error('Error fetching data:', error);
                });
        }
    },
})
