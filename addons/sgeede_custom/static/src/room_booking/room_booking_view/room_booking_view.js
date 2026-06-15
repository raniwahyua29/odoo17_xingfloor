/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { uniqueId } from '@web/core/utils/functions';

import { onWillStart, onWillUnmount, useEffect, useState, useRef, useExternalListener } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { serializeDateTime } from "@web/core/l10n/dates";
import { useInterval } from "@room/room_booking/useInterval";
import { RoomBookingView } from "@room/room_booking/room_booking_view/room_booking_view";

const INACTIVITY_TIMEOUT = 120000;

patch(RoomBookingView.prototype, {
    setup() {
        this.manageRoomUrl = `/room/${this.props.accessToken}`;
        this.state = useState({
            bookings: [],
            bookingName: null,
            attendeeIds: null,
            bookingToEdit: null,
            currentBooking: null,
            currentDate: this.now.startOf("day"),
            scheduleBooking: false,
            scheduleBookingQuickCreate: false,
        });
        this.attendees = useRef('attendees');
        // Show bookings updates in live
        this.busService = this.env.services.bus_service;
        this.busService.addChannel("room_booking#" + this.props.accessToken);
        this.busService.subscribe("booking/create", (bookings) =>
            bookings.forEach((booking) => this.addBooking(booking)),
        );
        this.busService.subscribe("booking/delete", (bookings) =>
            bookings.forEach((booking) => this.removeBooking(booking.id)),
        );
        this.busService.subscribe("booking/update", (bookings) =>
            bookings.forEach((booking) => this.udpateBooking(booking)),
        );
        this.busService.subscribe("reload", (url) => redirect(url));
        this.rpc = useService("rpc");
        this.notificationService = useService("notification");
        this.dialogService = useService("dialog");
        onWillStart(this.loadBookings);

        // Every second, check if a booking started/ended
        useInterval(this.refreshBookingView.bind(this), 1000);

        // If the user is inactive for more than the  INACTIVITY_TIMEOUT, reset the view
        ["pointderdown", "keydown"].forEach((event) =>
            useExternalListener(window, event, () => {
                clearTimeout(this.inactivityTimer);
                this.inactivityTimer = setTimeout(() => {
                    this.resetBookingForm();
                }, INACTIVITY_TIMEOUT);
            }),
        );
        onWillUnmount(() => clearTimeout(this.inactivityTimer));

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
            },
            () => [
                this.attendees.el
            ]
        );
    },
    quickCreateBooking(duration) {
        this.scheduleBooking(
            this.state.bookingName,
            this.state.attendeeIds,
            this.now,
            this.now.plus({ minutes: duration }),
        );
    },
    resetBookingForm() {
        this.state.scheduleBooking = false;
        this.state.scheduleBookingQuickCreate = false;
        this.state.bookingToEdit = null;
        this.state.bookingName = null;
        this.state.attendeeIds = null;
    },
    editBooking(bookingId, name, attendeeIds, start, end) {
        const attendee_ids = [[6, 0, attendeeIds ? attendeeIds.map(attendee => attendee.id) : []]];

        this.rpc(`${this.manageRoomUrl}/booking/${bookingId}/update`, {
            name,
            attendee_ids: attendee_ids,
            start_datetime: serializeDateTime(start),
            stop_datetime: serializeDateTime(end),
        });
        this.resetBookingForm();
    },
    scheduleBooking(name, attendeeIds, start, end) {
        this.resetBookingForm();
        const attendee_ids = [[6, 0, attendeeIds ? attendeeIds.map(attendee => attendee.id) : []]];

        this.rpc(`${this.manageRoomUrl}/booking/create`, {
            name: name || _t("Public Booking"),
            attendee_ids: attendee_ids,
            start_datetime: serializeDateTime(start),
            stop_datetime: serializeDateTime(end),
        });
    },
    refreshBookingView() {
        // Check if current booking is finished
        if (this.state.currentBooking?.interval.end < this.now) {
            this.removeBooking(this.state.currentBooking.id);
        }
        const currentBooking =
            this.state.bookings[0]?.interval.start < this.now ? this.state.bookings[0] : null;
        // Check if next booking has started or if current booking has been
        // rescheduled later
        if (this.state.currentBooking !== currentBooking) {
            this.state.currentBooking = currentBooking;
        }
        // Update the currentDate that is used in the sidebar
        if (this.state.currentDate.day !== this.now.startOf("day").day) {
            this.state.currentDate = this.now.startOf("day");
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
