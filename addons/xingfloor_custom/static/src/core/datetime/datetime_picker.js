/** @odoo-module **/


import { Component, onWillRender, onWillUpdateProps, useState } from "@odoo/owl";
import {
    deleteConfirmationMessage,
    ConfirmationDialog,
} from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useOwnedDialogs, useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { useModelWithSampleData } from "@web/model/model";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { useSetupView } from "@web/views/view_hook";
import { DateTimePicker } from "@web/core/datetime/datetime_picker";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { ViewScaleSelector } from "@web/views/view_components/view_scale_selector";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";
import { localization } from "@web/core/l10n/localization";
import { ensureArray } from "@web/core/utils/arrays";
import {
    MAX_VALID_DATE,
    MIN_VALID_DATE,
    clampDate,
    is24HourFormat,
    isInRange,
    isMeridiemFormat,
    today,
} from "@web/core/l10n/dates";
import { jsonrpc } from "@web/core/network/rpc_service";
import { DateTimePickerPopover } from "@web/core/datetime/datetime_picker_popover";

const { DateTime, Info } = luxon;

/**
 * @param {NullableDateTime} date1
 * @param {NullableDateTime} date2
 */
const earliest = (date1, date2) => (date1 < date2 ? date1 : date2);


/**
 * @param {NullableDateTime} date1
 * @param {NullableDateTime} date2
 */
const latest = (date1, date2) => (date1 > date2 ? date1 : date2);

const numberRange = (min, max) => [...Array(max - min)].map((_, i) => i + min);

const getStartOfWeek = (date) => {
    const { weekStart } = localization;
    return date.set({ weekday: date.weekday < weekStart ? weekStart - 7 : weekStart });
};

/**
 * @param {DateTime} date
 */
const getStartOfDecade = (date) => Math.floor(date.year / 10) * 10;

/**
 * @param {NullableDateTime | "today"} value
 * @param {NullableDateTime | "today"} defaultValue
 */
const parseLimitDate = (value, defaultValue) =>
    clampDate(value === "today" ? today() : value || defaultValue, MIN_VALID_DATE, MAX_VALID_DATE);

const toDateItem = ({ isOutOfRange = false, isValid = true, label, range, extraClass, isGreen, isRed, isBlue, resModel, fieldName, date }) => ({
    id: range[0].toISODate(),
    includesToday: isInRange(today(), range),
    isOutOfRange,
    isValid,
    label: String(range[0][label]),
    range,
    extraClass,
    isGreen,
    isRed,
    isBlue,
    resModel,
    fieldName,
    date,
});

/**
 * @param {DateItem[]} weekDayItems
 * @returns {WeekItem}
 */
const toWeekItem = (weekDayItems) => ({
    number: weekDayItems[3].range[0].weekNumber,
    days: weekDayItems,
});

// Time constants
const HOURS = numberRange(0, 24).map((hour) => [hour, String(hour)]);
const MINUTES = numberRange(0, 60).map((minute) => [minute, String(minute || 0).padStart(2, "0")]);
const SECONDS = [...MINUTES];
const MERIDIEMS = ["AM", "PM"];

/**
 * Precision levels
 * @type {Map<PrecisionLevel, PrecisionInfo>}
 */
const PRECISION_LEVELS = new Map()
    .set("days", {
        mainTitle: _t("Select month"),
        nextTitle: _t("Next month"),
        prevTitle: _t("Previous month"),
        step: { month: 1 },
        getTitle: (date, { additionalMonth }) => {
            const titles = [`${date.monthLong} ${date.year}`];
            if (additionalMonth) {
                const next = date.plus({ month: 1 });
                titles.push(`${next.monthLong} ${next.year}`);
            }
            return titles;
        },
        getItems: (
            date,
            { additionalMonth, maxDate, minDate, showWeekNumbers, isDateValid, dayCellClass, resModel, fieldName, isRed, isGreen, isBlue, color }
        ) => {
            const startDates = [date];
            if (additionalMonth) {
                startDates.push(date.plus({ month: 1 }));
            }
            return startDates.map((date, i) => {
                const monthRange = [date.startOf("month"), date.endOf("month")];
                /** @type {WeekItem[]} */
                const weeks = [];

                // Generate 6 weeks for current month
                let startOfNextWeek = getStartOfWeek(monthRange[0]);
                for (let w = 0; w < 6; w++) {
                    const weekDayItems = [];
                    // Generate all days of the week
                    for (let d = 0; d < 7; d++) {
                        const day = startOfNextWeek.plus({ day: d });
                        const range = [day, day.endOf("day")];
                        const getDate = day.toISODate();

                        const dayItem = toDateItem({
                            isOutOfRange: !isInRange(day, monthRange),
                            isValid: isInRange(range, [minDate, maxDate]) && isDateValid?.(day),
                            label: "day",
                            range,
                            extraClass: dayCellClass?.(day) || "",
                            date: getDate,
                        });

                        weekDayItems.push(dayItem);
                        if (d === 6) {
                            startOfNextWeek = day.plus({ day: 1 });
                        }
                    }
                    weeks.push(toWeekItem(weekDayItems));
                }

                // Generate days of week labels
                const daysOfWeek = weeks[0].days.map((d) => [
                    d.range[0].weekdayShort,
                    d.range[0].weekdayLong,
                    Info.weekdays("narrow", { locale: d.range[0].locale })[d.range[0].weekday - 1],
                ]);
                if (showWeekNumbers) {
                    daysOfWeek.unshift(["#", _t("Week numbers"), "#"]);
                }

                return {
                    id: `__month__${i}`,
                    number: monthRange[0].month,
                    daysOfWeek,
                    weeks,
                };
            });
        },
    })
    .set("months", {
        mainTitle: _t("Select year"),
        nextTitle: _t("Next year"),
        prevTitle: _t("Previous year"),
        step: { year: 1 },
        getTitle: (date) => String(date.year),
        getItems: (date, { maxDate, minDate }) => {
            const startOfYear = date.startOf("year");
            return numberRange(0, 12).map((i) => {
                const startOfMonth = startOfYear.plus({ month: i });
                const range = [startOfMonth, startOfMonth.endOf("month")];
                return toDateItem({
                    isValid: isInRange(range, [minDate, maxDate]),
                    label: "monthShort",
                    range,
                });
            });
        },
    })
    .set("years", {
        mainTitle: _t("Select decade"),
        nextTitle: _t("Next decade"),
        prevTitle: _t("Previous decade"),
        step: { year: 10 },
        getTitle: (date) => `${getStartOfDecade(date) - 1} - ${getStartOfDecade(date) + 10}`,
        getItems: (date, { maxDate, minDate }) => {
            const startOfDecade = date.startOf("year").set({ year: getStartOfDecade(date) });
            return numberRange(-GRID_MARGIN, GRID_COUNT + GRID_MARGIN).map((i) => {
                const startOfYear = startOfDecade.plus({ year: i });
                const range = [startOfYear, startOfYear.endOf("year")];
                return toDateItem({
                    isOutOfRange: i < 0 || i >= GRID_COUNT,
                    isValid: isInRange(range, [minDate, maxDate]),
                    label: "year",
                    range,
                });
            });
        },
    })
    .set("decades", {
        mainTitle: _t("Select century"),
        nextTitle: _t("Next century"),
        prevTitle: _t("Previous century"),
        step: { year: 100 },
        getTitle: (date) => `${getStartOfCentury(date) - 10} - ${getStartOfCentury(date) + 100}`,
        getItems: (date, { maxDate, minDate }) => {
            const startOfCentury = date.startOf("year").set({ year: getStartOfCentury(date) });
            return numberRange(-GRID_MARGIN, GRID_COUNT + GRID_MARGIN).map((i) => {
                const startOfDecade = startOfCentury.plus({ year: i * 10 });
                const range = [startOfDecade, startOfDecade.plus({ year: 10, millisecond: -1 })];
                return toDateItem({
                    label: "year",
                    isOutOfRange: i < 0 || i >= GRID_COUNT,
                    isValid: isInRange(range, [minDate, maxDate]),
                    range,
                });
            });
        },
    });

const GRID_MARGIN = 1;
const GRID_COUNT = 10;

const NULLABLE_DATETIME_PROPERTY = [DateTime, { value: false }, { value: null }];

DateTimePickerPopover.props.pickerProps = {
    type: Object, shape: {
        ...DateTimePicker.props, fieldName: { type: String, optional: true },
        resModel: { type: String, optional: true },
    }
};

DateTimePicker.props = {
    ...DateTimePicker.props,
    fieldName: { type: String, optional: true },
    resModel: { type: String, optional: true },
    isRed: { type: Boolean, optional: true },
    isGreen: { type: Boolean, optional: true },
    isBlue: { type: Boolean, optional: true },
};

patch(DateTimePicker.prototype, {
    async getColor(months) {
        const resModel = this.props?.resModel || false;
        const fieldName = this.props?.fieldName || false;

        let defaultResult = false;
        const itemPromises = [];

        if (months && fieldName === 'delivery_date' &&
            (
                (resModel === 'sale.order') ||
                (resModel === 'xf.sales.order.delivery.wizard') ||
                (resModel === 'xf.reschedule.from.picking.wizard') ||
                (resModel === 'xf.reschedule.reason.wizard') ||
                (resModel === 'xf.request.postpone.wizard') ||
                (resModel === 'xf.request.postpone.from.sale.wizard') ||
                (resModel === 'stock.picking') ||
                (resModel === 'xf.create.sale.wizard')
            )
        ) {
            const url = '/xingfloor/get_schedule_configuration';

            // Add the API call promise to itemPromises array
            itemPromises.push(
                $.ajax({
                    type: "POST",
                    dataType: 'json',
                    url: url,
                    contentType: "application/json; charset=utf-8",
                    data: JSON.stringify({
                        'jsonrpc': "2.0",
                        'method': "call",
                        'params': {
                            'months': months,
                        }
                    })
                }).then(response => {
                    if (response && response.result) {
                        if (response && response.result) {
                            defaultResult = response.result;
                        }
                    }
                }).catch(error => {
                    console.error('Error fetching color data for item:', error);
                })
            );
        }

        await Promise.all(itemPromises);
        return defaultResult;
    },

    async getInstallerColor(months) {
        const resModel = this.props?.resModel || false;
        const fieldName = this.props?.fieldName || false;

        let defaultResult = false;
        const itemPromises = [];
        if (months && fieldName === 'installation_date' &&
            (
                (resModel === 'sale.order') ||
                (resModel === 'xf.sales.order.installation.wizard') ||
                (resModel === 'xf.reschedule.from.task.wizard') ||
                (resModel === 'xf.reschedule.wo.from.picking.wizard') ||
                (resModel === 'xf.reschedule.reason.wizard') ||
                (resModel === 'xf.request.postpone.wizard') ||
                (resModel === 'xf.add.survey.wizard') ||
                (resModel === 'xf.site.survey') ||
                (resModel === 'xf.request.postpone.from.sale.wizard') ||
                (resModel === 'project.task') ||
                (resModel === 'xf.create.sale.wizard')
            )
        ) {
            const url = '/xingfloor/get_installer_schedule_configuration';

            // Add the API call promise to itemPromises array
            itemPromises.push(
                $.ajax({
                    type: "POST",
                    dataType: 'json',
                    url: url,
                    contentType: "application/json; charset=utf-8",
                    data: JSON.stringify({
                        'jsonrpc': "2.0",
                        'method': "call",
                        'params': {
                            'months': months,
                        }
                    })
                }).then(response => {
                    if (response && response.result) {
                        if (response && response.result) {
                            defaultResult = response.result;
                        }
                    }
                }).catch(error => {
                    console.error('Error fetching color data for item:', error);
                })
            );
        }

        await Promise.all(itemPromises);
        return defaultResult;
    },

    get activePrecisionLevel() {
        return PRECISION_LEVELS.get(this.state.precision);
    },

    /**
     * @param {PrecisionLevel} minPrecision
     * @param {PrecisionLevel} maxPrecision
     */
    filterPrecisionLevels(minPrecision, maxPrecision) {
        const levels = [...PRECISION_LEVELS.keys()];
        return levels.slice(levels.indexOf(minPrecision), levels.indexOf(maxPrecision) + 1);
    },

    setup() {
        this.availableHours = HOURS;
        this.availableMinutes = MINUTES;
        /** @type {PrecisionLevel[]} */
        this.allowedPrecisionLevels = [];
        /** @type {Item[]} */
        this.items = [];
        this.title = "";
        this.shouldAdjustFocusDate = false;

        this.state = useState({
            /** @type {DateTime | null} */
            focusDate: null,
            /** @type {DateTime | null} */
            hoveredDate: null,
            /** @type {[number, number, number][]} */
            timeValues: [],
            /** @type {PrecisionLevel} */
            precision: this.props.minPrecision,
            colorPicker: { isRed: false, isGreen: false, isBlue: false },
            apiCalled: false,
        });

        this.onPropsUpdated(this.props);
        onWillUpdateProps((nextProps) => this.onPropsUpdated(nextProps));

        onWillRender(() => this.onWillRender());
    },


    onWillRender() {
        const { hoveredDate } = this.state;
        const precision = this.activePrecisionLevel;
        const getterParams = {
            additionalMonth: this.additionalMonth,
            maxDate: this.maxDate,
            minDate: this.minDate,
            showWeekNumbers: this.props.showWeekNumbers ?? !this.props.range,
            isDateValid: this.props.isDateValid,
            dayCellClass: this.props.dayCellClass,
            resModel: this.props.resModel,
            fieldName: this.props.fieldName,
            isRed: false,
            isGreen: false,
            isBlue: false,
            color: false,
        };
        const referenceDate = this.state.focusDate;
        this.title = precision.getTitle(referenceDate, getterParams);
        this.items = precision.getItems(referenceDate, getterParams);

        if (this.props.fieldName == 'delivery_date') {
            const months = this.items
            const getSchedule = this.getColor(months); // Use await here
            this.getColor(months).then(getColorPicker => {
                if (getColorPicker) {
                    const scheduleData = getColorPicker?.data;
                    months.forEach(month => {
                        const weeks = month?.weeks;
                        if (weeks) {
                            weeks.forEach(week => {
                                const days = week?.days;
                                if (days.length > 0) {
                                    days.forEach(day => {
                                        const date = day.id;
                                        const matchingData = scheduleData.find(data => data?.date === date);
                                        if (matchingData) {
                                            const spans = document.querySelectorAll('.z-index-1[data-day="' + date + '"]');
                                            spans.forEach(span => {
                                                // Change the color based on the matching data
                                                if (matchingData.isRed) {
                                                    span.style.color = '#b22727'; // Red color
                                                } else if (matchingData.isGreen) {
                                                    span.style.color = '#12997e'; // Green color
                                                }
                                            });
                                        }
                                    });
                                }

                            });
                        }
                    });


                }
            });
        } else if (this.props.fieldName == 'installation_date') {
            const months = this.items
            const getSchedule = this.getColor(months); // Use await here
            this.getInstallerColor(months).then(getColorPicker => {
                if (getColorPicker) {
                    const scheduleData = getColorPicker?.data;
                    months.forEach(month => {
                        const weeks = month?.weeks;
                        if (weeks) {
                            weeks.forEach(week => {
                                const days = week?.days;
                                if (days.length > 0) {
                                    days.forEach(day => {
                                        const date = day.id;
                                        const matchingData = scheduleData.find(data => data?.date === date);
                                        if (matchingData) {
                                            const spans = document.querySelectorAll('.z-index-1[data-day="' + date + '"]');
                                            spans.forEach(span => {
                                                // Change the color based on the matching data
                                                if (matchingData.isRed) {
                                                    span.style.color = '#b22727'; // Red color
                                                } else if (matchingData.isGreen) {
                                                    span.style.color = '#12997e'; // Green color
                                                }
                                            });
                                        }
                                    });
                                }

                            });
                        }
                    });


                }
            });
        }

        this.selectedRange = [...this.values];
        this.highlightedRange = [...this.values];

        if (hoveredDate) {
            [this.selectedRange] = this.applyValueAtIndex(hoveredDate, this.props.focusedDateIndex);
            if (this.props.range && this.selectedRange.every(Boolean)) {
                this.highlightedRange = [
                    earliest(this.selectedRange[0], this.values[0]),
                    latest(this.selectedRange[1], this.values[1]),
                ];
            }
        }
    },

    /**
     * @param {DateTimePickerProps} props
     */
    onPropsUpdated(props) {
        /** @type {[NullableDateTime] | NullableDateRange} */
        this.values = ensureArray(props.value).map((value) =>
            value && !value.isValid ? null : value
        );
        this.availableHours = HOURS;
        this.availableMinutes = MINUTES.filter((minute) => !(minute[0] % props.rounding));
        this.availableSeconds = props.rounding ? [] : SECONDS;
        this.allowedPrecisionLevels = this.filterPrecisionLevels(
            props.minPrecision,
            props.maxPrecision
        );

        this.additionalMonth = props.range && !this.env.isSmall;
        this.maxDate = parseLimitDate(props.maxDate, MAX_VALID_DATE);
        this.minDate = parseLimitDate(props.minDate, MIN_VALID_DATE);
        if (this.props.type === "date") {
            this.maxDate = this.maxDate.endOf("day");
            this.minDate = this.minDate.startOf("day");
        }

        if (this.maxDate < this.minDate) {
            throw new Error(`DateTimePicker error: given "maxDate" comes before "minDate".`);
        }

        const timeValues = this.values.map((val) => [
            (val || DateTime.local()).hour,
            val?.minute || 0,
            val?.second || 0,
        ]);
        if (props.range) {
            this.state.timeValues = timeValues;
        } else {
            this.state.timeValues = [];
            this.state.timeValues[props.focusedDateIndex] = timeValues[props.focusedDateIndex];
        }

        this.shouldAdjustFocusDate = !props.range;
        this.adjustFocus(this.values, props.focusedDateIndex);
        this.handle12HourSystem();
        this.state.timeValues = this.state.timeValues.map((timeValue) => timeValue.map(String));
    },

    /**
     * Happens when a date item is selected:
     * - first tries to zoom in on the item
     * - if could not zoom in: date is considered as final value and triggers a hard select
     * @param {DateItem} dateItem
     */
    zoomOrSelect(dateItem) {
        if (!dateItem.isValid) {
            // Invalid item
            return;
        }
        if (this.zoomIn(dateItem.range[0])) {
            // Zoom was successful
            return;
        }
        const [value] = dateItem.range;
        const valueIndex = this.props.focusedDateIndex;
        const isValid = this.validateAndSelect(value, valueIndex);
        this.shouldAdjustFocusDate = isValid && !this.props.range;
    },
});