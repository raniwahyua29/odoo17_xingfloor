from odoo import models, fields, api
from odoo.exceptions import ValidationError

class XfSelectPartnerWizard(models.TransientModel):
    _name = "xf.select.partner.wizard"
    _description = 'Xingfloor Select Partner Wizard'

    xf_select_partnerline_wiz_ids = fields.One2many('xf.select.partner.line.wizard','xf_select_partner_wiz_id')
    change_customer_wizard_id = fields.Many2one('xf.change.customer.wizard', string='Change Customer Wizard')

class XfSelectPartnerLineWizard(models.TransientModel):
    _name = "xf.select.partner.line.wizard"
    _description = 'Xingfloor Select Partner Line Wizard'

    xf_select_partner_wiz_id = fields.Many2one('xf.select.partner.wizard')
    partner_id = fields.Many2one('res.partner', 'Name')
    phone = fields.Char('Phone')
    email = fields.Char('Email')
    company_id = fields.Many2one('res.company', 'Company')
    parent_id = fields.Many2one('res.partner','Related Company')
    sale_id = fields.Many2one('sale.order', 'Sale Order')
    salesperson_ids = fields.Many2many('res.users', 'xf_select_partner_users_rel','xf_select_partner_id','users', string="Salesperson")
    survey_id = fields.Many2one('xf.site.survey', 'Survey')
    name = fields.Char('Contact Name',related='partner_id.name', store=True)
    crm_lead_id = fields.Many2one('crm.lead', 'Crm Lead')
    account_move_id = fields.Many2one('account.move', 'Account Move')

    def action_add_partner(self):
        if self.env.context.get('from_change_customer'):
            change_wiz = self.xf_select_partner_wiz_id.change_customer_wizard_id
            if not change_wiz:
                raise ValidationError("Change Customer wizard not found.")

            change_wiz.partner_id = self.partner_id.id

            return {
                'type': 'ir.actions.act_window',
                'name': 'Change Customer',
                'res_model': 'xf.change.customer.wizard',
                'res_id': change_wiz.id,
                'view_mode': 'form',
                'target': 'new',
            }

        if self.env.context.get('is_from_survey'):
            self.survey_id.with_context(skip_survey_validation=True).write({
                'customer_id': self.partner_id.id, 
                'attention': self.partner_id.name 
            })
        elif self.crm_lead_id:
            self.crm_lead_id.write({'partner_id': self.partner_id.id, 'attention': self.partner_id.name})
        elif self.account_move_id:
            self.account_move_id.write({'partner_id': self.partner_id.id, 'attention': self.partner_id.name})
        else:
            self.sale_id.write({'partner_id': self.partner_id.id, 'attention': self.partner_id.name})
        return