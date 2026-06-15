from odoo import api, fields, models, tools, _

class ProductTemplate(models.Model):
    _inherit = "product.template"

    email_recipients = fields.One2many(comodel_name='product.email.recipient', inverse_name='product_tmpl_id', string='Recipients')

class ProductEmailRecipient(models.Model):
    _name = 'product.email.recipient'

    product_tmpl_id = fields.Many2one('product.template', string='Product')
    partner_id = fields.Many2one('res.partner', string='Partner')
    email = fields.Char('Email')

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        for recipient in self:
            recipient.email = ''
            if recipient.partner_id and recipient.partner_id.email:
                recipient.email = recipient.partner_id.email