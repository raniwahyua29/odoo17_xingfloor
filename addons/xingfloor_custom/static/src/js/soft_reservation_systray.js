/** @odoo-module **/

import { Component, useState, onWillDestroy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dropdown } from "@web/core/dropdown/dropdown";

export class SoftReservationSystray extends Component {
    static template = "xingfloor_custom.SoftReservationSystray";
    static components = { Dropdown };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.user = useService("user");
        this.busService = this.env.services.bus_service;
        this.state = useState({ unreadCount: 0, notifications: [] });

        this.fetchNotifications();

        // Listen for real-time bus notifications to refresh the count immediately
        const onNotification = (ev) => {
            const notifications = ev.detail;
            if (Array.isArray(notifications)) {
                const hasSoftNotif = notifications.some(
                    (n) => n.type === "soft_reservation_notification"
                );
                if (hasSoftNotif) {
                    this.fetchNotifications();
                }
            } else if (notifications && notifications.type === "soft_reservation_notification") {
                this.fetchNotifications();
            }
        };
        this.busService.addEventListener("notification", onNotification);

        // Listen for document clicks (navigation/interactions) with 5-second throttling to avoid database spam
        let lastFetchTime = Date.now();
        const handleInteraction = () => {
            const now = Date.now();
            if (now - lastFetchTime > 5000) {
                lastFetchTime = now;
                this.fetchNotifications();
            }
        };
        document.addEventListener("click", handleInteraction);

        // Clean up listeners on destroy
        onWillDestroy(() => {
            this.busService.removeEventListener("notification", onNotification);
            document.removeEventListener("click", handleInteraction);
        });
    }

    async fetchNotifications() {
        try {
            const domain = [["recipient_id", "=", this.user.userId], ["is_read", "=", false]];
            const [records, count] = await Promise.all([
                this.orm.searchRead(
                    "xf.soft.reservation.history",
                    domain,
                    ["id", "create_date", "description", "user_id", "reservation_id"],
                    { limit: 10, order: "create_date desc" }
                ),
                this.orm.searchCount("xf.soft.reservation.history", domain)
            ]);
            this.state.notifications = records;
            this.state.unreadCount = count;
        } catch (e) {
            console.error("Error fetching soft reservation notifications", e);
        }
    }

    onBeforeOpen() {
        this.fetchNotifications();
    }

    async markAsRead(notification) {
        try {
            await this.orm.write("xf.soft.reservation.history", [notification.id], { is_read: true });
            this.fetchNotifications();
        } catch (e) {
            console.error(e);
        }
    }

    async openNotification(notification) {
        await this.markAsRead(notification);
        if (notification.reservation_id) {
            try {
                const resData = await this.orm.read("xf.soft.reservation", [notification.reservation_id[0]], ["order_id"]);
                if (resData && resData.length > 0 && resData[0].order_id) {
                    this.action.doAction({
                        type: "ir.actions.act_window",
                        res_model: "sale.order",
                        res_id: resData[0].order_id[0],
                        views: [[false, "form"]],
                        target: "current",
                    });
                }
            } catch (e) {
                console.error("Failed to open sales order for notification", e);
            }
        }
    }
}

registry.category("systray").add("xingfloor_custom.soft_reservation_systray", { Component: SoftReservationSystray }, { sequence: 25 });
