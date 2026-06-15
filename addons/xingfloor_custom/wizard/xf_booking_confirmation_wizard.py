from odoo import models, fields, api
from odoo.exceptions import ValidationError
from dateutil.relativedelta import relativedelta
from odoo.tools import html_sanitize

class BookingConfirmationWizard(models.TransientModel):
    _name = 'xf.booking.confirmation.wizard'
    _description = 'XF Booking Confirmation Wizard'

    sale_order_id = fields.Many2one('sale.order', string="Sales Order", required=True)
    line_ids = fields.One2many('xf.booking.confirmation.wizard.line', 'wizard_id', string="Schedules")

    def action_confirm_booking(self):
        record = self.sale_order_id

        record.is_booking_locked = True
        
        booking_role = self.env['planning.role'].sudo().search([('name', '=', 'Booking')], limit=1)
        if not booking_role:
            raise ValidationError("Planning Role 'Booking' not found. Please create it first in Planning > Configuration > Roles.")

        remove_previous_books = self.env['planning.slot'].sudo().search([
            ('sale_id', '=', record.id),
            ('role_id', '=', booking_role.id)
        ])
        if remove_previous_books:
            remove_previous_books.unlink()

        contact = ''
        if record.attention and record.phone_attention:
            contact = f"{record.attention} ({record.phone_attention})"
        elif record.attention:
            contact = f"{record.attention}"
        elif record.phone_attention:
            contact = f"{record.phone_attention}"
        else:
            contact = '-'

        sqft_area = ''
        code = ''
        for line in record.order_line:
            if line.product_id:
                sqft = line.sqft or '-'
                area = line.area or '-'
                sqft_area += f", {sqft}/{area}"
                code += f"{line.product_id.display_name}, "
        if code.endswith(', '):
            code = code[:-2]
        if sqft_area.startswith(', '):
            sqft_area = sqft_area[2:]

        is_special = record.is_touch_up_order or record.is_repair_order
        special_type = 'touch_up' if record.is_touch_up_order else ('repair' if record.is_repair_order else False)

        dates_to_process = [
            ('delivery_date',      'delivery'),
            ('leveling_date',      'leveling'),
            ('dismantle_date',     'dismantle'),
            ('screeding_date',     'screeding'),
            ('installation_date',  'installation'),
            ('clear_rubbish_date', 'clear'),
        ]

        if is_special and special_type:
            dates_to_process.append(('date_order', special_type))

        booked_items_log = []

        for field_name, date_type in dates_to_process:
            if record.is_touch_up_order and date_type == 'delivery':
                continue
            if record.is_self_collect and date_type == 'delivery':
                continue
            
            start_dt = getattr(record, field_name, 'FIELD_NOT_FOUND')
            
            if start_dt and start_dt != 'FIELD_NOT_FOUND':
                has_end_date = False
                if field_name == 'date_order':
                    end_dt = start_dt + relativedelta(hours=2)
                else:
                    end_dt_attr = field_name + '_to'
                    end_dt = getattr(record, end_dt_attr, False)
                    if end_dt and end_dt > start_dt:
                        has_end_date = True
                    else:
                        end_dt = start_dt + relativedelta(hours=2)
                
                self.env['planning.slot'].sudo().create({
                    'start_datetime': start_dt,
                    'end_datetime': end_dt,
                    'user_id': record.driver_id.id if date_type == 'delivery' else False,
                    'sale_id': record.id,
                    'name': record.name,
                    'is_delivery': date_type == 'delivery',
                    'is_installation': date_type not in ['delivery', 'touch_up', 'repair'],
                    'role_id': booking_role.id,
                    'state': 'published',
                    'date_type': date_type,
                    'is_order': is_special and date_type == special_type,
                    'task_id': False,
                    'picking_id': False,
                    'is_manual': True,
                    'contact': contact,
                    'site_address': record.delivery_address if date_type == 'delivery' else record.jobsite_address,
                    'salesperson_id': record.user_id.id,
                    'customer_id': record.partner_id.id,
                    'padlock_no': record.padlock_no,
                    'directions': record.laying_direction,
                    'trim_door': record.trim_door,
                    'protection_sheet': record.protection_sheet,
                    'house_type': record.house_type,
                    'code': code,
                    'sqft_area': sqft_area,
                })
                
                str_start = start_dt.strftime('%d/%m/%Y %H:%M:%S')
            
                if has_end_date:
                    str_end = end_dt.strftime('%d/%m/%Y %H:%M:%S')
                    log_line = f"<li><b>{date_type.capitalize()}</b>: {str_start} &rarr; {str_end}</li>"
                else:
                    log_line = f"<li><b>{date_type.capitalize()}</b>: {str_start}</li>"
                
                booked_items_log.append(log_line)

        if booked_items_log:
            log_body = f"""
                <p><strong>Planning Slots Booked Successfully</strong></p>
                <ul>
                    {''.join(booked_items_log)}
                </ul>
            """
            safe_html_body = html_sanitize(log_body)
            record.message_post(
                body=safe_html_body,
                message_type='comment',
                subtype_xmlid='mail.mt_note'
            )
            
        return {'type': 'ir.actions.act_window_close'}

class BookingConfirmationWizardLine(models.TransientModel):
    _name = 'xf.booking.confirmation.wizard.line'
    _description = 'XF Booking Confirmation Wizard Line'

    wizard_id = fields.Many2one('xf.booking.confirmation.wizard', required=True, ondelete='cascade')
    type = fields.Char(string="Type")
    reference = fields.Char(string="Reference (From -> To)")