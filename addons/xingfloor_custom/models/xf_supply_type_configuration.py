from odoo import _, fields, models, api

class XfSupplyTypeConfiguration(models.Model):
    _name = 'xf.supply.type.configuration'
    _description = "Xingfloor Supply Type Configuration"


    supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
    name = fields.Char('Name', related="supply_type_id.name")
    company_id = fields.Many2one('res.company', 'Company')
    name_for_salesperson = fields.Char('Name For Salesperson')
    name_for_general = fields.Char('General Name')
    name_for_team = fields.Char('General Team Name')
    name_for_sales_team = fields.Char('Name for Sales Team')
    