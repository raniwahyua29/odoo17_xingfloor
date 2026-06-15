from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from dateutil.relativedelta import relativedelta
from odoo.tools import html_sanitize

class XfSoRescheduleDateWizard(models.TransientModel):
    _name = 'xf.so.reschedule.date.wizard'
    _description = 'Sales Order Date Reschedule Wizard'

    sale_order_id = fields.Many2one('sale.order', string="Sales Order", required=True)
    date_type = fields.Char(string="Date Type", required=True)
    date_label = fields.Char(string="Reschedule Target", readonly=True)
    
    new_start_date = fields.Datetime(string="New Start Date", required=False)
    new_end_date = fields.Datetime(string="New End Date")

    subtask_line_ids = fields.One2many('xf.so.reschedule.date.wizard.line', 'wizard_id', string="Subtasks")
    so_state_target = fields.Char(string="SO Status")
    @api.model
    def default_get(self, fields_list):
        res = super(XfSoRescheduleDateWizard, self).default_get(fields_list)
        active_id = self._context.get('active_id')
        date_type = self._context.get('date_type')
        
        if not active_id or not date_type:
            return res
            
        sale = self.env['sale.order'].browse(active_id)

        if active_id:
            sale = self.env['sale.order'].browse(active_id)
            res['so_state_target'] = sale.so_state if hasattr(sale, 'so_state') else sale.state
        
        mapping = {
            'delivery': ('delivery_date', 'Delivery Date'),
            'leveling': ('leveling_date', 'Leveling Date'),
            'dismantle': ('dismantle_date', 'Dismantle Date'),
            'screeding': ('screeding_date', 'Screeding Date'),
            'installation': ('installation_date', 'Installation Date'),
            'clear': ('clear_rubbish_date', 'Clear Rubbish Date'),
        }
        
        if date_type in mapping:
            field_name, label = mapping[date_type]
            res.update({
                'sale_order_id': sale.id,
                'date_type': date_type,
                'date_label': label,
                'new_start_date': getattr(sale, field_name, False),
            })
            
            end_field = f"{field_name}_to"
            if hasattr(sale, end_field) and date_type != 'clear':
                res.update({'new_end_date': getattr(sale, end_field, False)})
                
        if date_type == 'installation':
            tasks = self.env['project.task'].sudo().search([
                '|', ('sale_order_id', '=', sale.id), 
                     ('sale_line_id.order_id', '=', sale.id)
            ])
            
            if tasks:
                subtasks = tasks.mapped('xf_project_subtask_ids')
                line_vals = []
                for st in subtasks:
                    selection_label = dict(st._fields['date_type'].selection).get(st.date_type, st.date_type) if st.date_type else '-'
                    
                    line_vals.append((0, 0, {
                        'subtask_id': st.id,
                        'name': st.name,
                        'date_type': selection_label,
                        'current_date': st.date_deadline,
                    }))
                    
                if line_vals:
                    res['subtask_line_ids'] = line_vals
                    
        return res

    def _get_field_name(self):
        """ Mengambil nama field database berdasarkan date_type """
        mapping = {
            'delivery': 'delivery_date',
            'leveling': 'leveling_date',
            'dismantle': 'dismantle_date',
            'screeding': 'screeding_date',
            'installation': 'installation_date',
            'clear': 'clear_rubbish_date',
            'touch_up': 'date_order',
            'repair': 'date_order',
        }
        field_name = mapping.get(self.date_type)
        if not field_name:
            raise ValidationError("Invalid date type configuration.")
        return field_name

    def _get_planning_role_id(self, sale):
        if sale.so_state == 'waiting_admin_approval':
            return sale.company_id.book_role_id.id
            
        booking_role = self.env['planning.role'].sudo().search([('name', '=', 'Booking')], limit=1)
        return booking_role.id if booking_role else False

    def _prepare_planning_slot_values(self, sale, end_dt):
        contact = '-'
        if sale.attention and sale.phone_attention:
            contact = f"{sale.attention} ({sale.phone_attention})"
        elif sale.attention:
            contact = sale.attention
        elif sale.phone_attention:
            contact = sale.phone_attention

        sqft_area, code = '', ''
        for line in sale.order_line:
            if line.product_id:
                sqft = line.sqft or '-'
                area = line.area or '-'
                sqft_area += f", {sqft}/{area}"
                code += f"{line.product_id.display_name}, "
        if code.endswith(', '): code = code[:-2]
        if sqft_area.startswith(', '): sqft_area = sqft_area[2:]

        return {
            'start_datetime': self.new_start_date,
            'end_datetime': end_dt,
            'user_id': sale.driver_id.id if self.date_type == 'delivery' else False,
            'sale_id': sale.id,
            'name': sale.name,
            'is_delivery': self.date_type == 'delivery',
            'is_installation': self.date_type != 'delivery' and self.date_type not in ['touch_up', 'repair'],
            'role_id': self._get_planning_role_id(sale),
            'state': 'published',
            'date_type': self.date_type,
            'is_order': self.date_type in ['touch_up', 'repair'],
            'task_id': False,
            'picking_id': False,
            'is_manual': True,
            'contact': contact,
            'site_address': sale.delivery_address if self.date_type == 'delivery' else sale.jobsite_address,
            'salesperson_id': sale.user_id.id,
            'customer_id': sale.partner_id.id,
            'padlock_no': sale.padlock_no,
            'directions': sale.laying_direction,
            'trim_door': sale.trim_door,
            'protection_sheet': sale.protection_sheet,
            'house_type': sale.house_type,
            'code': code,
            'sqft_area': sqft_area,
        }

    def action_confirm_reschedule(self):
        self.ensure_one()
        sale = self.sale_order_id

        if self.date_type == 'installation' and self.subtask_line_ids:
            self._reschedule_installation_subtasks(sale)
            return {'type': 'ir.actions.act_window_close'}
        
        field_name = self._get_field_name()
        end_field = f"{field_name}_to" if self.date_type not in ['clear', 'touch_up', 'repair'] else False

        if not self.new_start_date:
            vals = {field_name: False}
            if end_field and hasattr(sale, end_field):
                vals[end_field] = False
            sale.sudo().write(vals)

            self.env['planning.slot'].sudo().search([
                ('sale_id', '=', sale.id),
                ('date_type', '=', self.date_type)
            ]).unlink()

            sale.message_post(body=f"Cleared schedule and removed planning slot for: {self.date_label}")
            return {'type': 'ir.actions.act_window_close'}

        vals = {field_name: self.new_start_date}
        if end_field and hasattr(sale, end_field):
            if self.new_end_date and self.new_end_date <= self.new_start_date:
                raise ValidationError("The end date of a shift should be after its start date.")
            vals[end_field] = self.new_end_date if self.new_end_date else False
            
        sale.sudo().write(vals)
        
        planning_slots = self.env['planning.slot'].sudo().search([
            ('sale_id', '=', sale.id),
            ('date_type', '=', self.date_type)
        ])
        
        if self.date_type != 'clear' and self.new_end_date:
            end_dt = self.new_end_date
        else:
            end_dt = self.new_start_date + relativedelta(hours=2)

        if planning_slots:
            planning_slots.write({
                'start_datetime': self.new_start_date,
                'end_datetime': end_dt,
            })
            log_msg = f"Rescheduled {self.date_label} to {self.new_start_date}"
        else:
            slot_vals = self._prepare_planning_slot_values(sale, end_dt)
            self.env['planning.slot'].sudo().create(slot_vals)
            log_msg = f"Filled previously empty schedule. Created new planning slot for {self.date_label} starting at {self.new_start_date}"

        if self.new_end_date and self.date_type != 'clear':
            log_msg += f" to {self.new_end_date}"
        elif self.new_start_date and not planning_slots:
            log_msg += " (End date default +2 hours)"
            
        sale.message_post(body=log_msg)
                    
        return {'type': 'ir.actions.act_window_close'}

    def _reschedule_installation_subtasks(self, sale):
        subtask_logs = []
        for line in self.subtask_line_ids:
            if line.new_date:
                str_current = line.current_date.strftime('%d/%m/%Y %H:%M:%S') if line.current_date else '-'
                str_new = line.new_date.strftime('%d/%m/%Y %H:%M:%S')

                line.subtask_id.sudo().with_context(
                    bypass_validation=True,      
                    skip_role_sync=True,         
                    skip_sync=True,              
                    create_from_planning=True    
                ).write({
                    'date_deadline': line.new_date
                })

                subtask_logs.append(
                    f"<li><b>{line.name}</b>: {str_current} &rarr; <b>{str_new}</b></li>"
                )
       
        if subtask_logs:
            log_body = f"""
                <p><strong>Installation Sub-tasks Rescheduled Successfully</strong></p>
                <ul>
                    {''.join(subtask_logs)}
                </ul>
            """
            safe_html_body = html_sanitize(log_body)
            
            sale.message_post(
                body=safe_html_body,
                message_type='comment',
                subtype_xmlid='mail.mt_note'
            )
    
class XfSoRescheduleDateWizardLine(models.TransientModel):
    _name = 'xf.so.reschedule.date.wizard.line'
    _description = 'Reschedule Wizard Subtask Line'

    wizard_id = fields.Many2one('xf.so.reschedule.date.wizard', string="Wizard", ondelete='cascade')
    subtask_id = fields.Many2one('xf.project.subtask', string="Subtask")
    
    name = fields.Char(string="Title")
    date_type = fields.Char(string="Type")
    current_date = fields.Datetime(string="Current Date")
    
    new_date = fields.Datetime(string="New Date")