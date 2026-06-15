from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import timedelta, datetime

class XfResheduleReasonWizard(models.TransientModel):
    _name = "xf.reschedule.reason.wizard"
    _description = 'Xingfloor Reschedule Reason Wizard'

    reschedule_date = fields.Datetime("Reschedule Date")
    reschedule_date_to = fields.Datetime("Reschedule End Date")
    reschedule_reason = fields.Many2one('xf.reason.list.master', "Reschedule Reason")
    reason_id = fields.Many2one('xf.reason.list.master','Reason')
    reschedule_text_reason = fields.Char('Other Reason')
    show_text_reason = fields.Boolean('Show Text Reason', compute="_compute_show_text_reason")
    reschedule_type = fields.Char('reschedule_type')
    active_model = fields.Char('active_model')
    active_id = fields.Integer('active_id')
    leveling_date = fields.Datetime('Leveling Date')
    screeding_date = fields.Datetime('Screeding Date')
    dismantle_date = fields.Datetime('Dismantle Date')
    scheduled_date = fields.Datetime('Delivery Date')
    clear_rubbish_date = fields.Datetime('Clear Rubbish Date')
    date_type = fields.Selection([
        ('delivery', 'Delivery'),
        ('installation', 'Installation'),
        ('leveling', 'Leveling'),
        ('screeding', 'Screeding'),
        ('dismantle', 'Dismantle'),
        ('survey', 'Survey'),
        ('clear', 'Clear Rubbish'),
    ], string="Date Type")

    @api.model
    def default_get(self, fields_list):
        res = super(XfResheduleReasonWizard, self).default_get(fields_list)
        context = dict(self._context or {})
        active_model = context.get('active_model')
        active_id = context.get('active_id')
        reschedule_type = context.get('reschedule_type')

        data = self.env[active_model].sudo().browse(active_id)
        
        reschedule_date = False
        # reschedule_date_to = False
        leveling_date = False
        screeding_date = False
        dismantle_date = False
        
        if reschedule_type == 'survey':
            reschedule_date = data.survey_date
        elif reschedule_type == 'installation':
            reschedule_date = data.installation_date
            # reschedule_date_to = data.installation_date_to
            leveling_date = data.leveling_date
            screeding_date = data.screeding_date
            dismantle_date = data.dismantle_date
        elif reschedule_type == 'delivery':
            reschedule_date = data.scheduled_date
        else:
            pass
        
        res.update({
            'active_model': active_model,
            'active_id': active_id,
            'reschedule_type': reschedule_type,
            'reschedule_date': reschedule_date,
            # 'reschedule_date_to': reschedule_date_to,
            'leveling_date': leveling_date,
            'screeding_date': screeding_date,
            'dismantle_date': dismantle_date,
            'date_type': reschedule_type,
        })

        return res

    # @api.onchange('reschedule_date')
    # def _onchange_reschedule_date(self):
    #     if self.reschedule_date and self.reschedule_date_to:
    #         if self.reschedule_date_to < self.reschedule_date:
    #             self.reschedule_date_to = self.reschedule_date

    def action_submit_reason(self):
        data = self.env[self.active_model].sudo().browse(self.active_id)
        
        reason = f"{self.reason_id.name}. {self.reschedule_text_reason + '.' if self.reschedule_text_reason else ''}"

        if self.reschedule_type == 'delivery' and self.date_type == 'delivery':
            if self.reschedule_date:
                is_red = self._check_red_date(self.reschedule_date)
                if is_red:
                    raise ValidationError("The delivery date exceeds the maximum daily deliveries. Please select another date or ask administrator to overwrite maximum daily deliveries.")
            
            delivery_date = self.reschedule_date
            prepare_date = delivery_date - timedelta(days=1)
            if prepare_date.weekday() == 6:  
                prepare_date -= timedelta(days=1)


            is_split = False
            is_main_split = False
            split_suffix = ''
            
            if data._name == 'stock.picking':
                picking_name = data.name or ''

                if picking_name.startswith('XTFDO') and '-' in picking_name:
                    parts = picking_name.rsplit('-', 1)
                    if len(parts) == 2 and parts[1].isdigit():
                        is_split = True
                        split_suffix = parts[1]
                        is_main_split = (parts[1] == '1')  


            if data._name == 'sale.order':
                sale_order = data
            elif data._name == 'project.task':
                sale_order = data.sale_order_id
            elif data._name == 'stock.picking':

                if is_split:

                    sale_order = self.env['sale.order'].sudo().search([('name', '=', data.origin)], limit=1)
                    
                    pick_name = data.name.replace('XTFDO', 'XTFPICK')
                    prepare_picking = self.env['stock.picking'].sudo().search([('name', '=', pick_name)], limit=1)
                    
                    if prepare_picking and prepare_picking.state not in ['cancel','done']:
                        prepare_picking.sudo().write({'scheduled_date': prepare_date})
                    

                    data.sudo().write({'scheduled_date': delivery_date})
                    

                    if is_main_split and sale_order:
                        sale_order.with_context(
                            reschedule_reason=reason,
                            skip_planning_onchange_sale=True,
                        ).write({
                            'delivery_date': delivery_date,
                        })
                    
                    return {'type': 'ir.actions.act_window_close'}
                else:

                    sale_order = self.env['sale.order'].sudo().search([('name', '=', data.origin)], limit=1)
            else:
                sale_order = False
                

            if not is_split and sale_order:
                pickings = sale_order.picking_ids.filtered(lambda p: p.state not in ['done', 'cancel'])
                prepare_pickings = pickings.filtered(lambda p: p.picking_type_code == 'internal')
                delivery_pickings = pickings.filtered(lambda p: p.picking_type_code == 'outgoing')

                if prepare_pickings:
                    prepare_pickings.sudo().write({'scheduled_date': prepare_date})
                if delivery_pickings:
                    delivery_pickings.sudo().write({'scheduled_date': delivery_date})


                data.with_context(reschedule_reason=reason).write({
                    'scheduled_date': delivery_date,
                    'date_deadline': delivery_date
                })
        elif self.reschedule_type == 'installation':
            is_red = data._check_red_installation_date(self.reschedule_date)
            if is_red:
                raise ValidationError("The installation date exceeds the maximum daily installations. Please select another date or ask administrator to overwrite maximum daily installations.")

            if self.date_type == 'installation':
                data.with_context(reschedule_reason=reason).write({ 
                    'installation_date': self.reschedule_date , 
                    # 'installation_date_to': self.reschedule_date_to
                })
            elif self.date_type == 'leveling':
                data.with_context(reschedule_reason=reason).write({ 'leveling_date': self.leveling_date })
                data.sale_order_id.with_context(
                    reschedule=True,
                    skip_planning_onchange_sale=True,
                ).write({'leveling_date': self.leveling_date})
                # if data.xf_project_subtask_ids:
                #     leveling_subtasks = data.xf_project_subtask_ids.filtered(lambda x: x.date_type == 'leveling')
                #     for sub in leveling_subtasks:
                #         sub.write({'date_deadline': self.leveling_date})

            elif self.date_type == 'screeding':
                data.with_context(reschedule_reason=reason).write({ 'screeding_date': self.screeding_date })
                data.sale_order_id.with_context(
                    reschedule=True,
                    skip_planning_onchange_sale=True,
                ).write({'screeding_date': self.screeding_date})
                # if data.xf_project_subtask_ids:
                #     screeding_subtasks = data.xf_project_subtask_ids.filtered(lambda x: x.date_type == 'screeding')
                #     for sub in screeding_subtasks:
                #         sub.write({'date_deadline': self.screeding_date})

            elif self.date_type == 'dismantle':
                data.with_context(reschedule_reason=reason).write({ 'dismantle_date': self.dismantle_date })
                data.sale_order_id.with_context(
                    reschedule=True,
                    skip_planning_onchange_sale=True,
                ).write({'dismantle_date': self.dismantle_date})

            elif self.date_type == 'clear':
                data.with_context(reschedule_reason=reason).write({ 'clear_rubbish_date': self.clear_rubbish_date })
                data.sale_order_id.with_context(
                    reschedule=True,
                    skip_planning_onchange_sale=True,
                ).write({'clear_rubbish_date': self.clear_rubbish_date})
                # if data.xf_project_subtask_ids:
                #     dismantle_subtasks = data.xf_project_subtask_ids.filtered(lambda x: x.date_type == 'dismantle')
                #     for sub in dismantle_subtasks:
                #         sub.write({'date_deadline': self.dismantle_date})

        elif self.reschedule_type == 'survey':
            data.with_context(reschedule_reason=reason).write({ 'survey_date': self.reschedule_date})
        else:
            pass

        return {'type': 'ir.actions.act_window_close'}
    
    def _check_red_date(self, reschedule_date):
        default_max_delivery = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_deliveries'))
        schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', reschedule_date)], limit=1)
        max_delivery_limit = schedule_config.do_number_of_task if schedule_config else default_max_delivery
        start_of_day = datetime.combine(reschedule_date, datetime.min.time())
        end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
        
        sale_orders = self.env['sale.order'].sudo().search_count([
            ('delivery_date', '>=', start_of_day),
            ('delivery_date', '<=', end_of_day),
            ('state', '!=', 'cancel'),
        ])
        if sale_orders >= max_delivery_limit:
            return True
        return False
    
    def _check_red_installation_date(self, reschedule_date):
        default_max_installation = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_max_daily_installations'))
        schedule_config = self.env['xf.schedule.configuration'].sudo().search([('date', '=', reschedule_date)], limit=1)
        max_installation_limit = schedule_config.do_number_of_task if schedule_config else default_max_installation
        start_of_day = datetime.combine(reschedule_date, datetime.min.time())
        end_of_day = start_of_day + timedelta(days=1) - timedelta(seconds=1)
        sale_orders = self.env['sale.order'].sudo().search_count([
            ('installation_date', '>=', start_of_day),
            ('installation_date', '<=', end_of_day),
            ('state', '!=', 'cancel'),
        ])
        if sale_orders >= max_installation_limit:
            return True
        return False
    
    @api.depends('reason_id')
    def _compute_show_text_reason(self):
        for record in self:
            if record.reason_id.is_other_reason:
                record.show_text_reason = True
            else:
                record.show_text_reason = False
