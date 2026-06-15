/** @odoo-module **/
function waitForModule(key, cb, retries = 40, interval = 250) {
    const hasModule = Array.from(odoo.loader.modules.keys()).includes(key);
    if (hasModule) {
        cb(require(key));
    } else if (retries > 0) {
        setTimeout(() => waitForModule(key, cb, retries - 1, interval), interval);
    } else {
        console.warn(`[Xingfloor Custom] Module ${key} not found after waiting.`);
    }
}

waitForModule("@spreadsheet/global_filters/plugins/global_filters_ui_plugin", (mod) => {
    const { GlobalFiltersUIPlugin } = mod;
    const { patch } = require("@web/core/utils/patch");
    const { Domain } = require("@web/core/domain");
    const { serializeDateTime, serializeDate } = require("@web/core/l10n/dates");
    const { constructDateRange, QUARTER_OPTIONS } = require("@web/search/utils/dates");
    const { DateTime } = luxon;
    const { getRelativeDateDomainCustom } = require("@xingfloor_custom/js/relative_domain");

    const MONTHS = {
        january: { value: 1, granularity: "month" },
        february: { value: 2, granularity: "month" },
        march: { value: 3, granularity: "month" },
        april: { value: 4, granularity: "month" },
        may: { value: 5, granularity: "month" },
        june: { value: 6, granularity: "month" },
        july: { value: 7, granularity: "month" },
        august: { value: 8, granularity: "month" },
        september: { value: 9, granularity: "month" },
        october: { value: 10, granularity: "month" },
        november: { value: 11, granularity: "month" },
        december: { value: 12, granularity: "month" },
    };

    patch(GlobalFiltersUIPlugin.prototype, {
        _getDateDomain(filter, fieldMatching) {
            const value = this.getGlobalFilterValue(filter.id);
            if (!value || !fieldMatching.chain) {
                return new Domain();
            }
            const field = fieldMatching.chain;
            const type = fieldMatching.type;
            const offset = fieldMatching.offset || 0;
            const now = DateTime.local();

            if (filter.rangeType === "from_to") {
                const serialize = type === "datetime" ? serializeDateTime : serializeDate;
                const from = value.from && serialize(DateTime.fromISO(value.from).startOf("day"));
                const to = value.to && serialize(DateTime.fromISO(value.to).endOf("day"));
                if (from && to) return new Domain(["&", [field, ">=", from], [field, "<=", to]]);
                if (from) return new Domain([[field, ">=", from]]);
                if (to) return new Domain([[field, "<=", to]]);
                return new Domain();
            }

            if (filter.rangeType === "relative") {
                return getRelativeDateDomainCustom(now, offset, value, field, type);
            }

            const noPeriod = !value.period || value.period === "empty";
            const noYear = value.yearOffset === undefined;
            if (noPeriod && noYear) {
                return new Domain();
            }

            const setParam = { year: now.year };
            const yearOffset = value.yearOffset || 0;
            const plusParam = { years: yearOffset };
            let granularity;
            if (noPeriod) {
                granularity = "year";
                plusParam.years += offset;
            } else {
                granularity = value.period.endsWith("_quarter") ? "quarter" : "month";
                switch (granularity) {
                    case "month":
                        setParam.month = MONTHS[value.period].value;
                        plusParam.month = offset;
                        break;
                    case "quarter":
                        setParam.quarter = QUARTER_OPTIONS[value.period].setParam.quarter;
                        plusParam.quarter = offset;
                        break;
                }
            }

            return constructDateRange({
                referenceMoment: now,
                fieldName: field,
                fieldType: type,
                granularity,
                setParam,
                plusParam,
            }).domain;
        },
    });
});
