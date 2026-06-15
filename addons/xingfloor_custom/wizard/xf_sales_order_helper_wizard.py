from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta

class XfSalesOrderHelperWizard(models.TransientModel):
    _name = "xf.sales.order.helper.wizard"
    _description = "Xingfloor Sales Order Helper Wizard"

    sale_id = fields.Many2one('sale.order', string="Sales Order")
    helper_ids = fields.Many2many("res.users", string="Helper")
    delivery_date = fields.Datetime('Delivery Date')
    reason_id = fields.Many2one('xf.reason.list.master','Reason')
    reschedule_text_reason = fields.Char('Other Reason')
    xf_sales_order_helper_line_wiz_ids = fields.One2many('xf.sales.order.helper.line.wizard', 'xf_sales_order_helper_wiz_id')
    show_text_reason = fields.Boolean('Show Text Reason', compute="_compute_show_text_reason")

    @api.model
    def default_get(self, fields):
        res = super(XfSalesOrderHelperWizard, self).default_get(fields)
        context = dict(self._context or {})
        active_id = context.get('active_id')

        sale = self.env['sale.order'].sudo().browse(active_id)
        reason = self.env['xf.reason.list.master'].search([('is_default','=',True)], limit=1)
        if reason:
            res.update({'reason_id': reason.id})
            
        if sale:
            res.update({ 
                'sale_id' : sale.id,
            })
        
        return res
    
    @api.onchange('helper_ids', 'delivery_date')
    def _onchange_delivery_lines(self):
        delivery_line = []
        existing_pick = self.xf_sales_order_helper_line_wiz_ids.mapped('picking_id.id')
        sale = self.sale_id

        if sale:
            domain = [('picking_type_code', '=', 'outgoing'), ('sale_id', '=', sale.id)]
            
            if self.delivery_date:
                domain.append(('scheduled_date', '!=', self.delivery_date))
            
            if not self.env.context.get('show_detail'):
                domain.append(('state', 'not in', ['cancel', 'done']))

            picking_ids = self.env['stock.picking'].sudo().search(domain)

            valid_existing_pick = [picking for picking in existing_pick if picking in picking_ids.ids]

            to_remove = self.xf_sales_order_helper_line_wiz_ids.filtered(
                lambda line: line.picking_id.id not in valid_existing_pick
            )
            self.xf_sales_order_helper_line_wiz_ids -= to_remove

            for pick in picking_ids:
                existing_line = self.xf_sales_order_helper_line_wiz_ids.mapped('picking_id').filtered(
                    lambda line: line.id == pick.id
                )
                if not existing_line:
                    lines = {
                        'picking_id': pick.id,
                        'scheduled_date': pick.scheduled_date,
                        'helper_ids': [(6, 0, pick.helper_ids.ids)] if pick.helper_ids else [],
                        'state': pick.state,
                    }
                    delivery_line.append((0, 0, lines))

        self.xf_sales_order_helper_line_wiz_ids = delivery_line

        if len(delivery_line) == 1:
            self.xf_sales_order_helper_line_wiz_ids.is_selected = True

            
    @api.depends('reason_id')
    def _compute_show_text_reason(self):
        for record in self:
            if record.reason_id.is_other_reason:
                record.show_text_reason = True
            else:
                record.show_text_reason = False
    
    def action_submit_reassign(self):
        selected_picking = self.get_selected_delivery()
        for pick in selected_picking.picking_id:
            if set(pick.helper_ids.ids) != set(self.helper_ids.ids):
                pick.write({'helper_ids': [(6, 0, self.helper_ids.ids)]})

                if pick.sale_id:
                    pick.sale_id.write({'helper_ids': [(6, 0, self.helper_ids.ids)]})

                    other_pickings = self.env['stock.picking'].search([
                        ('sale_id', '=', pick.sale_id.id),
                        ('state', '!=', 'cancel')
                    ])
                    for other_pick in other_pickings:
                        other_pick.write({'helper_ids': [(6, 0, self.helper_ids.ids)]})

                
    def action_submit_reschedule(self):
        is_red = self._check_red_date(self.delivery_date)
        if is_red:
            raise ValidationError("The delivery date exceeds the maximum daily deliveries. Please select another date or ask administrator to overwrite maximum daily deliveries.")
        selected_picking = self.get_selected_delivery()
        
        reason = f"{self.reason_id.name}. {self.reschedule_text_reason + '.' if self.reschedule_text_reason else ''}"
        
        for pick in selected_picking.picking_id:
            pick.with_context(reschedule_reason=reason).write({ 'scheduled_date': self.delivery_date, 'date_deadline': self.delivery_date })
    
    def get_selected_delivery(self):
        selected_picking = self.xf_sales_order_helper_line_wiz_ids.filtered(lambda line: line.is_selected)

        if not selected_picking:
            raise ValidationError(_("You must select at least one delivery to proceed."))
        
        return selected_picking
    
    def _check_red_date(self, delivery_date):
        default_max_delivery = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries'))
        schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', delivery_date)], limit=1)
        max_delivery_limit = schedule_config.do_number_of_task if schedule_config else default_max_delivery
        start_of_day = datetime.combine(delivery_date, datetime.min.time())
        end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
        sale_orders = self.env['sale.order'].sudo().search_count([
            ('delivery_date', '>=', start_of_day),
            ('delivery_date', '<=', end_of_day),
            ('state', '!=', 'cancel'),
        ])
        if sale_orders >= max_delivery_limit:
            return True
        return False

    
class XfSalesOrderDeliveryLineWizard(models.TransientModel):
    _name = 'xf.sales.order.helper.line.wizard'
    _description = "Xingfloor Sales Order Delivery Line Wizard"

    xf_sales_order_helper_wiz_id = fields.Many2one('xf.sales.order.helper.wizard')
    is_selected = fields.Boolean('Selected', default=False)
    picking_id = fields.Many2one('stock.picking', string="Name")
    scheduled_date = fields.Datetime('Delivery Date')
    helper_ids = fields.Many2many("res.users", string="Helper")
    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting', 'Waiting Another Operation'),
        ('assigned', 'Ready'),
        ('done', 'Done'),
        ('cancel', 'Cancelled')
    ])
