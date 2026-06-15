from odoo import models, fields, api
from ast import literal_eval

class SelectDateWizard(models.TransientModel):
    _name = 'xf.select.date.wizard'
    _description = 'Filter Date Wizard'

    date_from = fields.Date(string="Date From", required=True)
    date_to = fields.Date(string="Date To", required=True)
    
    def action_confirm(self):
        self.ensure_one()
        Picking = self.env['stock.picking']
        driver_type_obj = self.env['xf.user.type']
        driver_type = driver_type_obj.search([('name', '=', 'driver')], limit=1)
        if driver_type:
            drivers_m2m = self.env['res.users'].search([('xf_user_type_ids', 'in', driver_type.id)])
        else:
            drivers_m2m = self.env['res.users']

        drivers_selection = self.env['res.users'].search([('xingfloor_user_type', '=', 'driver')])

        all_drivers = (drivers_m2m + drivers_selection).sorted(key=lambda r: r.id)
        all_drivers = all_drivers.filtered(lambda r: r.id)

        existing_pickings = Picking.search([
            ('scheduled_date', '>=', self.date_from),
            ('scheduled_date', '<=', self.date_to),
            ('driver_id', 'in', all_drivers.ids),
            ('is_dummy_driver', '=', False),
        ])
        drivers_with_data = existing_pickings.mapped('driver_id')
        drivers_without_data = all_drivers - drivers_with_data

        Picking.search([('is_dummy_driver', '=', True)]).unlink()
        picking_type = self.env['stock.picking.type'].search([('code', '=', 'outgoing')], limit=1)

        for driver in drivers_without_data:
            Picking.create({
                'name': f'No Data ({driver.name})',
                'driver_id': driver.id,
                'scheduled_date': self.date_from,
                'state': 'draft',
                'picking_type_id': picking_type.id,
                'is_dummy_driver': True,
                'hide_sensitive_info': True,
            })

        act = self.env.ref('xingfloor_custom.xingfloor_driver_worker_action_dashboard')
        action = act.sudo().read()[0]
        base_context = literal_eval(act.context or "{}")

        base_context.update({
            'default_date_from': self.date_from.isoformat(),
            'default_date_to': self.date_to.isoformat(),
            'group_by': 'driver_id',
        })

        action['context'] = base_context
        action['domain'] = [
            ('scheduled_date', '>=', self.date_from),
            ('scheduled_date', '<=', self.date_to),
        ]
        action['target'] = 'main'
        action['clear_breadcrumb'] = True

        return action




