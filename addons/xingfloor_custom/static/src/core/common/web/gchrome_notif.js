odoo.define('xingfloor_custom.basic_notification', [], function (require) {
    "use strict";

    console.log("Notification script loaded.");

    // Check if Notification API is available
    if (!("Notification" in window)) {
        console.error("Notification API is not available in this browser.");
        return;
    }

    if (!("serviceWorker" in navigator)) {
        console.error("Service Workers are not supported in this browser.");
        return;
    }

    console.log("Notification API and Service Worker support detected.");

    // Request notification permission if not granted yet
    if (Notification.permission === "default") {
        console.log("Requesting notification permission...");
        Notification.requestPermission()
            .then(function (permission) {
                console.log(`Notification permission granted: ${permission}`);
            })
            .catch(function (error) {
                console.error("Error requesting notification permission:", error);
            });
    } else {
        console.log(`Notification permission already set to: ${Notification.permission}`);
    }

    // Trigger notifications after user clicks a button
    document.addEventListener('DOMContentLoaded', function () {
        console.log("DOM fully loaded and parsed.");
    
        // Ensure document.body exists
        if (document.body) {
            console.log("Document body found. Creating and appending the button to the DOM.");
            const button = document.createElement('button');
            button.textContent = "Click to Trigger Notification";
            button.style.position = 'fixed';
            button.style.bottom = '10px';
            button.style.right = '10px';
            button.style.padding = '10px';
            button.style.backgroundColor = '#007bff';
            button.style.color = '#fff';
            button.style.border = 'none';
            button.style.borderRadius = '5px';
            button.style.cursor = 'pointer';
    
            // Append the button to the page
            document.body.appendChild(button);
    
            // Add a click event listener to trigger the notification
            button.addEventListener('click', async function () {
                console.log("Button clicked.");
    
                if (Notification.permission === "granted") {
                    try {
                        console.log("Checking Service Worker registration...");
                        const registration = await navigator.serviceWorker.ready;
                        console.log("Service Worker is ready. Showing notification...");
    
                        // Use the Service Worker to show a notification
                        await registration.showNotification("Notification Triggered", {
                            body: "You clicked the button to trigger a notification."
                        });
                    } catch (error) {
                        console.error("Error showing notification via Service Worker:", error);
                    }
                } else {
                    console.warn("Notification permission is denied or still pending.");
                }
            });
        } else {
            console.error("document.body is not available.");
        }
    });
});
