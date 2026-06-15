/** @odoo-module **/

import { NavBar } from "@web/webclient/navbar/navbar";
import { patch } from "@web/core/utils/patch";
import { EnterpriseNavBar } from "@web_enterprise/webclient/navbar/navbar";

patch(EnterpriseNavBar.prototype, {
    setup() {
        super.setup();
        this.getAnnoucement()
    },

    getAnnoucement() {
        $.ajax({
            method: 'GET',
            url: '/get/announcement',
            data: {
                'model': 'xf.announcement',
            },
            dataType: 'json',
            success: function (data) {
                $(".msg_announ").text(data[0].body);
            }
        })
    },

    _updateMenuAppsIcon() {
        super._updateMenuAppsIcon()
        const appSubMenus = this.appSubMenus.el;

        // use mutation observer to detect body class change
        const observer = new MutationObserver((mutations) => {
            let elements = document.getElementById("msg_announ");
            mutations.forEach(mutation => {
                if (mutation.type === 'attributes') {
                    const bodyClass = document.body.classList;
                    if (!bodyClass.contains('o_home_menu_background')) {
                        const elements = document.getElementById("msg_announ");
                        if (elements) {
                            elements.remove()
                        }
                    } else {
                        const announcementContainer = document.getElementById("announcement-container")
                        if (!elements) {
                            elements = document.createElement("marquee");
                            elements.id = "msg_announ";
                            elements.classList.add("msg_announ");
                            announcementContainer.appendChild(elements);
                            this.getAnnoucement()
                        }
                    }
                }
            });
        });

        // Start observing the target node for configured mutations
        const targetNode = document.body;
        const config = { attributes: true, childList: false, subtree: false };
        observer.observe(targetNode, config);

    }
});