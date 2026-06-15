{
    'name': 'SGEEDE Website',
    'category': 'Uncategorized',
    'sequence': 1,
    'author': 'SGEEDE', 
    'website': 'https://www.sgeede.com', 
    'description': """
        SGEEDE Company Website Development
    """, 
    'depends': ['base', 'web', 'website_knowledge', 'stock', 'sale_subscription', 'survey'],
    'data': [
        'data/ir_cron.xml',
        'views/website_templates.xml',
        'views/website_assets.xml',
        'views/company_views.xml',
        'views/stock_orderpoint_views.xml',
        'views/product_views.xml',
        'views/account_move_views.xml',
        'views/res_partner_views.xml',

        'report/report_templates.xml',
        'security/ir.model.access.csv'
    ],
    'assets': {
        'web.assets_backend': [
            'sgeede_website/static/src/xml/*'
        ],
        'web.assets_frontend': [
            'sgeede_website/static/src/lib/lozad.js-master/dist/lozad.min.js',
            'sgeede_website/static/src/js/custom.js',
            'sgeede_website/static/src/css/custom.css',
        ],
        'web.report_assets_common': [
            'sgeede_website/static/src/scss/report_layout.scss'
        ]
    },
    'license': 'Other proprietary',   
}
