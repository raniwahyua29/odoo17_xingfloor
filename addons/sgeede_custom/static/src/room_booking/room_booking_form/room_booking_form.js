/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { uniqueId } from '@web/core/utils/functions';
import { scrollTo } from "@web/core/utils/scrolling";

import { onWillUpdateProps, onMounted, useEffect, useState, useRef } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { RoomBookingForm } from "@room/room_booking/room_booking_form/room_booking_form";

patch(RoomBookingForm, {
    props: { ...RoomBookingForm.props, attendeeIds: Array },
});

patch(RoomBookingForm.prototype, {
    setup() {
        this.root = useRef("root");
        this.rpc = useService("rpc");
        // If editing the current booking, show the current date as start otherwise the start
        // time slot would be hidden and we would not be able to change the start date
        this.state = useState({
            selectedDay: this.props.bookingToEdit
                ? luxon.DateTime.max(
                      this.props.bookingToEdit.interval.start.startOf("day"),
                      this.today,
                  )
                : this.today,
            bookingStart: this.props.bookingToEdit
                ? luxon.DateTime.max(this.props.bookingToEdit.interval.start, luxon.DateTime.now())
                : undefined,
            bookingEnd: this.props.bookingToEdit?.interval.end,
            bookingName: this.props.bookingToEdit?.name || this.props.bookingName,
            attendeeIds: this.props.bookingToEdit?.attendee_ids || this.props.attendeeIds,
        });
        this.bookingsByDate = this.computeBookingsByDate(
            this.props.bookings,
            this.props.bookingToEdit?.id,
        );
        this.weekInterval = luxon.Interval.fromDateTimes(
            this.state.selectedDay.startOf("week"),
            this.state.selectedDay.endOf("week"),
        );

        /**
         * View the selected booking to edit or recompute the bookingsByDate
         * if the list of bookings changed
         */
        onWillUpdateProps((nextProps) => {
            if (nextProps.bookingToEdit !== this.props.bookingToEdit) {
                // If editing the current booking, show the current date as start otherwise the
                // start time slot would be hidden and we would not be able to change the start
                // date
                this.state.selectedDay = luxon.DateTime.max(
                    nextProps.bookingToEdit.interval.start.startOf("day"),
                    this.today,
                );
                this.state.bookingStart = luxon.DateTime.max(
                    nextProps.bookingToEdit.interval.start,
                    luxon.DateTime.now(),
                );
                this.state.bookingEnd = nextProps.bookingToEdit.interval.end;
                this.state.bookingName = nextProps.bookingToEdit.name;
                this.state.attendeeIds = nextProps.bookingToEdit.attendee_ids;
            }
            this.bookingsByDate = this.computeBookingsByDate(
                nextProps.bookings,
                nextProps.bookingToEdit?.id,
            );
        });

        /**
         * Show the selected start or the "8am" slot at the top of the scheduler when changing day
         */
        useEffect(
            () => {
                const slot = this.root.el.querySelector(
                    `#slot${
                        this.state.bookingStart?.startOf("day").equals(this.state.selectedDay)
                            ? this.state.bookingStart.toFormat("HHmm")
                            : "0800"
                    }`,
                );
                if (slot) {
                    scrollTo(slot, { isAnchor: true });
                }

                if(this.state.attendeeIds) {
                    $(this.root.el.querySelector('#attendee_ids')).select2('data', Array.from(this.state.attendeeIds));
                } else {
                    $(this.root.el.querySelector('#attendee_ids')).select2('data', []);
                }
            },
            () => [this.state.selectedDay]
        );

        useEffect(
            (el) => {
                const self = this;

                $(el).select2(this._select2Wrapper(_t('Attendees'), true, function () {
                    return self.rpc('/attendee/search_read', {
                        fields: ['name'],
                        domain: [],
                    });
                }))

                $(el).on('change', function(ev) {
                    self.state.attendeeIds = $(ev.target).select2('data');
                });

                if(this.state.attendeeIds) {
                    $(el).select2('data', Array.from(self.state.attendeeIds));
                }
            },
            () => [
                this.root.el && this.root.el.querySelector('#attendee_ids')
            ]
        );
    },

    confirm() {
        if (this.props.bookingToEdit) {
            this.props.editBooking(
                this.props.bookingToEdit.id,
                this.state.bookingName,
                this.state.attendeeIds,
                this.props.bookingToEdit.interval.start < luxon.DateTime.now() &&
                    this.state.bookingStart < luxon.DateTime.now()
                    ? this.props.bookingToEdit.interval.start
                    : this.state.bookingStart,
                this.state.bookingEnd,
            );
        } else {
            this.props.createBooking(
                this.state.bookingName,
                this.state.attendeeIds,
                this.state.bookingStart,
                this.state.bookingEnd,
            );
        }
    },

    _select2Wrapper(attendee, multi, fetchFNC, nameKey) {
        nameKey = nameKey || 'name';

        var values = {
            placeholder: attendee,
            allowClear: true,
            formatNoMatches: false,
            selection_data: false,
            fetch_rpc_fnc: fetchFNC,
            formatSelection: function (data, container, fmt) {
                if (data.attendee) {
                    data.text = data.attendee;
                }
                return fmt(data.text);
            },
            createSearchChoice: function (term, data) {
                var addedAttendees = $(this.opts.element).select2('data');
                if (addedAttendees.concat(data).filter(attendee => {
                    return attendee.text.toLowerCase().localeCompare(term.toLowerCase()) === 0;
                }).length === 0) {
                    if (this.opts.can_create) {
                        return {
                            id: uniqueId("attendee_"),
                            create: true,
                            attendee: term,
                            text: _t("Create new %s '%s'", attendee, term),
                        };
                    } else {
                        return undefined;
                    }
                }
            },
            fill_data: function (query, data) {
                var self = this,
                    attendees = {results: []};
                data.forEach((obj) => {
                    if (self.matcher(query.term, obj[nameKey])) {
                        attendees.results.push({id: obj.id, text: obj[nameKey]});
                    }
                });
                query.callback(attendees);
            },
            query: function (query) {
                var self = this;
                // fetch data only once and store it
                if (!this.selection_data) {
                    this.fetch_rpc_fnc().then(function (data) {
                        self.can_create = data.can_create;
                        self.fill_data(query, data.read_results);
                        self.selection_data = data.read_results;
                    });
                } else {
                    this.fill_data(query, this.selection_data);
                }
            }
        };

        if (multi) {
            values['multiple'] = true;
        }

        return values;
    },
});
