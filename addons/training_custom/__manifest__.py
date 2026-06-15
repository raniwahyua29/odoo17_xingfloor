# -*- coding: utf-8 -*-
{
    'name': 'Training Custom',
    'version': '1.0',
    'category': 'Customization',
    'summary': 'Basic Odoo training',
    'description': """
Add new models and fields for training purpose.
    """,
    'depends': [],
    'data': [
        'security/ir.model.access.csv',
        'views/training_customer_views.xml'
    ],
    'demo': [],
    'assets': {},
    'license': 'OEEL-1',
}
