from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta
import json

class XfRescheduleFromPickingWizard(models.TransientModel):
    _name = "xf.reschedule.from.picking.wizard"
    _description = "Xingfloor Reschedule From Picking Wizard"

    sale_id = fields.Many2one('sale.order', string="Sales Order")
    driver_id = fields.Many2one('res.users', 'Driver')
    delivery_date = fields.Datetime('Delivery Date')
    reason_id = fields.Many2one('xf.reason.list.master','Reason')
    reschedule_text_reason = fields.Char('Other Reason')
    xf_reschedule_from_picking_line_wiz_ids = fields.One2many('xf.reschedule.from.picking.line.wizard', 'xf_reschedule_from_picking_wiz_id')
    is_other_reason = fields.Boolean('Is Other Reason', related="reason_id.is_other_reason")

    @api.model
    def default_get(self, fields):
        res = super(XfRescheduleFromPickingWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_id = context.get('active_id')

        picking = self.env['stock.picking'].browse(active_id)

        if picking:
            if picking.state == 'done':
                raise ValidationError("Sorry, this picking has been delivered.")

            lines = []
            values = {
                'picking_id': picking.id,
                'driver_id': picking.driver_id.id
            }
            lines.append((0,0,values))


            res.update({ 
                'sale_id' : picking.sale_id.id,
                'delivery_date': picking.sale_id.delivery_date,
                'driver_id': picking.driver_id.id,
                'xf_reschedule_from_picking_line_wiz_ids': lines
            })

        return res
    
    def action_submit_reassign(self):
        for pick in self:
            context = dict(pick.env.context or {})
            active_id = context.get("active_id")
            picking = pick.env["stock.picking"].browse(active_id)
            if (self.driver_id != picking.driver_id):
                picking.write({'driver_id': self.driver_id.id})

    def action_submit_reschedule(self):
        self.ensure_one()
        context = dict(self.env.context or {})
        active_id = context.get("active_id")

        if not active_id:
            raise ValidationError(_("No active picking found."))

        picking = self.env["stock.picking"].browse(active_id)

        if not picking:
            raise ValidationError(_("Invalid stock picking record."))
        
        if not self.delivery_date:
            raise ValidationError(_("Please select a new delivery date."))
        is_red = picking._check_red_date(self.delivery_date)
        if is_red:
            raise ValidationError("The delivery date exceeds the maximum daily deliveries. Please select another date or ask administrator to overwrite maximum daily deliveries.")

        reschedule_reason = self.reason_id.name
        if self.is_other_reason and self.reschedule_text_reason:
            reschedule_reason += f". {self.reschedule_text_reason}"

        picking.write({
            "scheduled_date": self.delivery_date,
            "date_deadline": self.delivery_date,
            "wo_details": False,
            "installer_data": "{}",
        })

        if picking.sale_id:
            picking.sale_id.with_context(
                reschedule_reason=reschedule_reason,
                skip_planning_onchange_sale=True,
            ).write({
                "delivery_date": self.delivery_date,
            })

        return {
            "type": "ir.actions.client",
            "tag": "reload",
        }
    
    
    
class XfRescheduleFromPickingLineWizard(models.TransientModel):
    _name = 'xf.reschedule.from.picking.line.wizard'
    _description = 'Xingfloor Reschedule From Picking Line Wizard'

    xf_reschedule_from_picking_wiz_id = fields.Many2one('xf.reschedule.from.picking.wizard')
    picking_id = fields.Many2one('stock.picking', string="Name")
    driver_id = fields.Many2one('res.users', string="Driver")




class XfRescheduleWOFromPickingWizard(models.TransientModel):
    _name = "xf.reschedule.wo.from.picking.wizard"
    _description = "Xingfloor Reschedule WO From Picking Wizard"

    installation_date = fields.Datetime('Installation Date')
    xf_reschedule_installation_line_wiz_ids = fields.One2many('xf.reschedule.wo.from.picking.line.wizard', 'xf_reschedule_installation_line_wiz_id')
    reason_id = fields.Many2one('xf.reason.list.master','Reason')
    reschedule_text_reason = fields.Char('Other Reason')
    show_text_reason = fields.Boolean('Show Text Reason', compute="_compute_show_text_reason")

    @api.model
    def default_get(self, fields):
        res = super(XfRescheduleWOFromPickingWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_id = context.get('active_id')

        if active_id:
            picking = self.env['stock.picking'].browse(active_id)
            
            installer_data = json.loads(picking.installer_data) if picking.installer_data else {}

            line_values = []
            if 'lines' in installer_data:
                for line in installer_data['lines']:
                    if 'task_id' in line:
                        task = self.env['project.task'].browse(line['task_id']) 
                        line_values.append((0, 0, {
                            'task_id': task.id,
                            'installation_date': task.installation_date or False 
                        }))


            res['xf_reschedule_installation_line_wiz_ids'] = line_values

        return res
    
    @api.depends('reason_id')
    def _compute_show_text_reason(self):
        for record in self:
            if record.reason_id.is_other_reason:
                record.show_text_reason = True
            else:
                record.show_text_reason = False
    
    def action_submit_reschedule(self):
        is_red = self._check_red_installation_date(self.installation_date)
        if is_red:
            raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")
        
        reason = f"{self.reason_id.name}. {self.reschedule_text_reason + '.' if self.reschedule_text_reason else ''}"

        picking = self.env['stock.picking'].browse(self._context.get('active_id'))
        if picking and picking.installer_data:
            installer_data = json.loads(picking.installer_data) 
        else:
            installer_data = {'lines': []}

        for line in self.xf_reschedule_installation_line_wiz_ids:
            if line.is_selected and line.task_id:
                line.task_id.with_context(reschedule_reason=reason).write({'installation_date': self.installation_date})

                installer_data['lines'] = [l for l in installer_data['lines'] if l.get('task_id') != line.task_id.id]

        picking.write({'installer_data': json.dumps(installer_data)})
        wizard_action = picking.action_assign_installer()

        wizard = self.env[wizard_action['res_model']].with_context(
            wizard_action['context']
        ).create({})

        wizard.action_confirm_assign_installer()
    
    def _check_red_installation_date(self, installation_date):
        default_max_installation = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations'))
        schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', installation_date)], limit=1)
        max_installation_limit = schedule_config.do_number_of_task if schedule_config else default_max_installation
        start_of_day = datetime.combine(installation_date, datetime.min.time())
        end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
        sale_orders = self.env['sale.order'].sudo().search_count([
            ('installation_date', '>=', start_of_day),
            ('installation_date', '<=', end_of_day),
            ('state', '!=', 'cancel'),
        ])
        if sale_orders >= max_installation_limit:
            return True
        return False

        
    
class XfRescheduleWOFromPickingLineWizard(models.TransientModel):
    _name = 'xf.reschedule.wo.from.picking.line.wizard'
    _description = 'Xingfloor Reschedule WO From Picking Line Wizard'

    xf_reschedule_installation_line_wiz_id = fields.Many2one('xf.reschedule.wo.from.picking.wizard')
    task_id = fields.Many2one('project.task', string='Installation')
    installation_date = fields.Datetime('Installation Date')
    is_selected = fields.Boolean('Selected', default=False)