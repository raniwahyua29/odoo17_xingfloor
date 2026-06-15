# -*- coding: utf-8 -*- 
{
    'name': 'SGEEDE Rebrand',
    'category': 'Hidden',
    'version': '1.0',
    'author': "SGEEDE",
    'website': "https://www.sgeede.com/", 
    'license': 'LGPL-3',
    'description':
        """
SGEEDE Enterprise Web Client.
===========================

This module is SGEEDE's Enterprise Web Client.
        """,
    'depends': ['base', 'web', 'mail', 'website', 'web_enterprise', 'point_of_sale', 'survey'],
    'installable': True,
    'auto_install': True,
    'data': [
        'security/ir.model.access.csv',
        'views/webclient_templates.xml',
        'views/pos_assets_index.xml',
        'wizard/sgeede_views.xml',
    ],
    'qweb': [
    ],
    'assets': {
        'web.assets_backend': [
            '/sgeede_rebrand/static/src/js/core/**/*',
            '/sgeede_rebrand/static/src/js/webclient/webclient.js',
            'sgeede_rebrand/static/src/js/webclient/user_menu_items.js',
        ],
        'point_of_sale._assets_pos': [
            'sgeede_rebrand/static/src/views/pos_navbar.xml',
        ],
    },
    'license': '',
}
