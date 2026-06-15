/** @odoo-module **/
function waitForModule(key, cb, retries = 40, interval = 250) {
    const hasModule = Array.from(odoo.loader.modules.keys()).includes(key);
    if (hasModule) {
        try {
            const mod = require(key);
            cb(mod);
        } catch (e) {
            setTimeout(() => waitForModule(key, cb, retries - 1, interval), interval);
        }
        return;
    }
    if (retries > 0) {
        setTimeout(() => waitForModule(key, cb, retries - 1, interval), interval);
    }
}

window.addEventListener("load", () => {
    waitForModule("@spreadsheet/helpers/constants", (mod) => {
        if (!mod || !Array.isArray(mod.RELATIVE_DATE_RANGE_TYPES)) {
            return;
        }
        const arr = mod.RELATIVE_DATE_RANGE_TYPES;
        if (!arr.find(x => x.type === "this_month")) {
            arr.push({ type: "this_month", description: "This Month" });
        }
        if (!arr.find(x => x.type === "spesific_last_month")) {
            arr.push({ type: "spesific_last_month", description: "Last Month" });
        }
    });
});
