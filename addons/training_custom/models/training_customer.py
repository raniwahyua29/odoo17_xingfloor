# -*- coding: utf-8 -*-
from odoo import api, fields, models, SUPERUSER_ID, _

class TrainingCustomer(models.Model):
    _name = 'training.customer'
    _description = 'Customers'

    name = fields.Char('Name')
    date_of_birth = fields.Date('Date of Birth')
    gender = fields.Selection([('male', 'Male'), ('female', 'Female')], 'Gender')
    sales_limit = fields.Float('Sales Limit')