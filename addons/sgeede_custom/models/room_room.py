# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

class RoomRoom(models.Model):
    _inherit = 'room.room'

    def _notify_booking_view(self, method, bookings=False):
        """The room booking page is meant to be used on a 'static' device (such
        as a tablet) and is not expected to be reloaded manually. We thus need
        a way to notify the frontend page of any change inside the room
        configuration (in which case we reload the view to apply those changes)
        or any booking update.
        """
        self.ensure_one()
        if method == "reload":
            self.env["bus.bus"]._sendone(f"room_booking#{self.access_token}", "reload", self.room_booking_url)
        elif method in ["create", "delete", "update"]:
            self.env["bus.bus"]._sendone(
                f"room_booking#{self.access_token}",
                f"booking/{method}",
                [{
                    "id": booking.id,
                    "attendee_ids": [{'id': attendee.id, 'text': attendee.name} for attendee in booking.attendee_ids],
                    "name": booking.name,
                    "start_datetime": booking.start_datetime,
                    "stop_datetime": booking.stop_datetime,
                } for booking in (bookings or [])]
            )
        else:
            raise NotImplementedError(f"Method '{method}' is not implemented for '_notify_booking_view'")