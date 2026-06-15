# -*- coding: utf-8 -*-
{
    'name': "sgeede_amazon_s3_integration",
    'summary': "Integration with Amazon S3 for file storage",
    'description': """
        This module integrates Odoo with Amazon S3 for file storage, allowing users to store and retrieve files directly from S3 buckets. It provides a seamless way to manage large files and backups, enhancing the scalability and reliability of file management in Odoo applications.
    """,
    'author': "SGEEDE",
    'website': "https://sgeede.com",
    'category': 'Technical',
    'version': '1.0',
    'depends': ['base', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/sgeede_amazon_bucket_views.xml',
        'views/sgeede_amazon_object_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
        'data/ir_cron.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sgeede_amazon_s3_integration/static/src/**/*',
        ]
    },
}

