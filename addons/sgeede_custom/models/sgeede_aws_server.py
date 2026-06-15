from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError

class SgeedeAWSServer(models.Model):
    _name = "sgeede.aws.server"
    _rec_name = "name"

    name = fields.Char('Name')
    server_type = fields.Many2one('sgeede.aws.server.type', string='Type Server')
    category_id = fields.Many2one('sgeede.aws.server.category', string='Category')
    cost = fields.Float("Cost", compute='_compute_cost', store=True)
    cost_ri = fields.Float('Cost RI', compute='_compute_cost', store=True)
    currency_id = fields.Many2one('res.currency', 'Currency', related="server_type.currency_id")
    subscription_id = fields.Many2one('sale.order', string='Subscription', domain="[('is_subscription', '=', True)]")
    note = fields.Html('Notes', related='subscription_id.internal_note')
    plan_id = fields.Many2one('sale.subscription.plan', related="subscription_id.plan_id", string='Recurring Plan')
    fee = fields.Monetary(string='Recurring Fee', related="subscription_id.recurring_total")
    subs_currency_id = fields.Many2one('res.currency', 'Subscription Currency', related="subscription_id.currency_id")
    state_id = fields.Many2one('sgeede.aws.server.state', string='State')
    remarks = fields.Text('Remarks')
    margin = fields.Float('Margin', compute='_compute_cost', store=True)
    margin_ri = fields.Float('Margin RI', compute='_compute_cost', store=True)
    percentage = fields.Float('Percentage', compute='_compute_cost', store=True)
    percentage_ri = fields.Float('Percentage RI', compute='_compute_cost', store=True)
    is_api = fields.Boolean('Is API', default=False)
    fee_in_currency = fields.Monetary(string='Recurring Fee', compute='_compute_fee_in_currency', store=True)
    default_currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)

    @api.depends('subscription_id', 'fee')
    def _compute_fee_in_currency(self):
        for server in self:
            cost = 0
            rate = server.subs_currency_id.rate
            if rate:
                cost = server.fee * rate
            server.fee_in_currency = cost

    @api.depends('server_type', 'server_type.cost', 'server_type.cost_ri', 'subscription_id', 'subscription_id.recurring_total', 'currency_id.rate')
    def _compute_cost(self):
        for server in self:
            cost = 0
            cost_ri = 0
            margin = 0
            margin_ri = 0
            percentage = 0
            percentage_ri = 0
            if server.server_type:
                server_type = server.server_type
                rate = server.currency_id.rate
                if rate:
                    cost = server_type.cost * rate
                    cost_ri = server_type.cost_ri * rate
                key_num = 1
                if server.plan_id.billing_period_unit == 'week':
                    key_num = server.plan_id.billing_period_value / 4
                elif server.plan_id.billing_period_unit == 'year':
                    key_num = server.plan_id.billing_period_value * 12
                elif server.plan_id.billing_period_unit == 'month':
                    key_num = server.plan_id.billing_period_value

                margin = (server.fee_in_currency / key_num) - cost
                margin_ri = (server.fee_in_currency / key_num) - cost_ri
                percentage = margin / cost if cost > 0 else 1
                percentage_ri =  margin_ri / cost_ri if cost_ri > 0 else 1

            server.cost = cost
            server.cost_ri = cost_ri
            server.margin = margin
            server.margin_ri = margin_ri
            server.percentage = percentage
            server.percentage_ri = percentage_ri
    
    def write(self, vals_list):
        if vals_list.get('subscription_id', 0):
            sub_id = vals_list['subscription_id']
            servers = self.search([('subscription_id', '=', sub_id)])
            if servers:
                raise UserError("Subscription Already in Use: This subscription is currently active on another server. Please choose a different subscription for this server")
        super(SgeedeAWSServer, self).write(vals_list)

class SgeedeAWSServerType(models.Model):
    _name = "sgeede.aws.server.type"
    _rec_name = "name"

    name = fields.Char('Name')
    cost = fields.Float('Cost')
    cost_ri = fields.Float('Cost RI')
    currency_id = fields.Many2one('res.currency', string='Currency')

class SgeedeAWSServerState(models.Model):
    _name = "sgeede.aws.server.state"
    _rec_name = "name"

    name = fields.Char('Name')

class SgeedeAWSServerCategory(models.Model):
    _name = "sgeede.aws.server.category"
    _rec_name = "name"

    name = fields.Char('Name')