/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export const notificationSoundService = {
    dependencies: ["bus_service", "notification"],
    
    start(env, { bus_service, notification }) {
        const _playNotificationSound = () => {
            try {
                const audio = new Audio('/xingfloor_custom/static/src/sound/touchup_notification.mp3');
                audio.volume = 1;
                audio.play().catch(function(error) {
                    console.log('Could not play notification sound:', error);
                });
            } catch (error) {
                console.log('Audio not supported:', error);
            }
        };

        bus_service.addEventListener("notification", (ev) => {
            const notifications = ev.detail;
            
            if (Array.isArray(notifications)) {
                notifications.forEach((notif) => {
                    if (notif && notif.type === "simple_notification" && notif.payload && notif.payload.play_sound) {
                        _playNotificationSound();
                    }
                });
            }
            else if (notifications && notifications.type === "simple_notification" && notifications.payload && notifications.payload.play_sound) {
                _playNotificationSound();
                
            }
        });
        
        return {
            playNotificationSound: _playNotificationSound,
        };
    }
};

registry.category("services").add("notification_sound", notificationSoundService);