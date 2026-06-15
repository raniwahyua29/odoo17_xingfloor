# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

class RoomBooking(models.Model):
    _inherit = 'room.booking'

    def write(self, vals):
        bookings_by_room = self.grouped("room_id")
        res = super().write(vals)
        # Notify frontend of updated bookings
        if new_room_id := vals.get("room_id"):
            new_room = self.env["room.room"].browse(new_room_id)
            for room, bookings in bookings_by_room.items():
                room._notify_booking_view("delete", bookings)
                new_room._notify_booking_view("create", bookings)
        elif {"name", "attendee_ids", "start_datetime", "stop_datetime"} & vals.keys():
            for room, bookings in bookings_by_room.items():
                room._notify_booking_view("update", bookings)
        return res

    attendee_ids = fields.Many2many('hr.employee', 'room_id', 'employee_id', 'room_room_hr_employee_rel', string='Attendees')