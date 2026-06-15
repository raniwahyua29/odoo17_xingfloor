from odoo import api, fields, Command, models, _


class CommissionPlan(models.Model):
    _inherit = 'commission.plan'

    product_id = fields.Many2one(
    'product.product',
    'Purchase Default Product',
    domain=[('purchase_ok', '=', True)],
    required=True,
    copy=True,
    default=lambda self: self.env.ref('xingfloor_custom.product_commission', raise_if_not_found=False))
    commission_type = fields.Selection([
        ('driver','Driver'),
        ('installer','Installer'),
        ('salesperson','Salesperson'),
    ], string="Commission Type")
    commission_rate = fields.Monetary('Commission Rate')
    currency_id = fields.Many2one('res.currency', 'Currency', related="company_id.currency_id")
    xf_commission_rule_percentage_ids = fields.One2many('xf.commission.rule.percentage', 'plan_id')
    xf_commission_rule_incentive_ids = fields.One2many('xf.commission.rule.incentive', 'plan_id')
    xf_commission_rule_quarter_ids = fields.One2many('xf.commission.rule.quarter', 'plan_id')
    xf_commission_rule_referral_ids = fields.One2many('xf.commission.rule.referral', 'plan_id')
    xf_commission_rule_entertaiment_ids = fields.One2many('xf.commission.rule.entertaiment', 'plan_id')
    xf_commission_rule_rental_ids = fields.One2many('xf.commission.rule.rental', 'plan_id')
    start_period = fields.Date(string="Start Period", required=True)
    end_period = fields.Date(string="End Period", required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('done', 'Done'),
    ], string='Status', default='draft', tracking=True, required=True)

    def action_approve(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            rec.state = 'approved'

    def action_done(self):
        for rec in self:
            if rec.state != 'approved':
                continue
            rec.state = 'done'

    def action_reset_draft(self):
        for rec in self:
            rec.state = 'draft'

class CommissionRule(models.Model):
    _inherit = 'commission.rule'

    pricelist_id = fields.Many2one('product.pricelist', string='Pricelist', ondelete="cascade", copy=True, default=lambda self: self._get_default_pricelist())
    uom_type = fields.Selection([
        ('box','Box'),
        ('pcs','Pcs'),
    ], string="Box / PC")
    amount = fields.Monetary('Amount')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', 'Currency', related="company_id.currency_id")
    commission_type = fields.Selection([
        ('driver','Driver'),
        ('installer','Installer'),
        ('salesperson','Salesperson'),
    ], string="Commission Type", related="plan_id.commission_type")
    min_qty = fields.Float('Min Qty')
    supply_install_id = fields.Many2one('xf.supply.and.installation.type', 'Supply Install')
    category_id = fields.Many2one('product.category', 'Product Category', required=False, ondelete='cascade', copy=True)

    def _get_default_pricelist(self):
        pricelist = self.env['product.pricelist'].sudo().search([('company_id','=',self.env.company.id),('currency_id','=',self.env.company.currency_id.id)], limit=1)
        return pricelist

class XfCommissionRulePercentage(models.Model):
    _name = 'xf.commission.rule.percentage'
    _description = 'Xingfloor Commission Rule Percentage'

    name = fields.Char('Name')
    plan_id = fields.Many2one('commission.plan', 'Plan')
    min_amount = fields.Float('Min')
    max_amount = fields.Float('Max')
    percentage = fields.Float('Commission %')

class XfCommissionRuleIncentive(models.Model):
    _name = 'xf.commission.rule.incentive'
    _description = 'Xingfloor Commission Rule Incentive'

    name = fields.Char('Name')
    plan_id = fields.Many2one('commission.plan', 'Plan')
    amount = fields.Float('Received Amount')
    min_amount = fields.Float('Min')
    max_amount = fields.Float('Max')
    incentive_amount = fields.Float('Incentive Amount')

class XfCommissionRuleQuarter(models.Model):
    _name = 'xf.commission.rule.quarter'
    _description = 'Xingfloor Commission Rule Quarter'

    name = fields.Char('Name')
    plan_id = fields.Many2one('commission.plan', 'Plan')
    sales_amount = fields.Float('Received Amount')
    amount = fields.Float('Amount')

class XfCommissionRuleReferral(models.Model):
    _name = 'xf.commission.rule.referral'
    _description = 'Xingfloor Commission Rule Referral'

    name = fields.Char('Name')
    plan_id = fields.Many2one('commission.plan', 'Plan')
    amount = fields.Float('Received Amount')
    min_amount = fields.Float('Min')
    max_amount = fields.Float('Max')
    percentage = fields.Float('Referral Fee %')


class XfCommissionRuleEntertaiment(models.Model):
    _name = 'xf.commission.rule.entertaiment'
    _description = 'Xingfloor Commission Rule Entertaiment'

    name = fields.Char('Name')
    plan_id = fields.Many2one('commission.plan', 'Plan')
    sales_amount = fields.Float('Sales Amount')
    amount = fields.Float('Commission Amount')

class XfCommissionRuleRental(models.Model):
    _name = 'xf.commission.rule.rental'
    _description = 'Xingfloor Commission Rule Rental'

    name = fields.Char('Name')
    plan_id = fields.Many2one('commission.plan', 'Plan')
    sales_amount = fields.Float('Sales Amount')
    min_amount = fields.Float('Min')
    max_amount = fields.Float('Max')
    amount = fields.Float('Commission Amount')