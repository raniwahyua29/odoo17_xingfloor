# -*- coding: utf-8 -*-
{
    'name': 'Emmerxion AI',
    'version': '1.0',
    'category': 'Custom',
    'summary': 'Emmerxion AI custom.',
    'author': 'SGEEDE',
    'license': 'LGPL-3',
    'description': '''
        Emmerxion AI, equipped with tools capability and vector store.
    ''',
    'depends': ['website'],
    'data': [
        'security/ir.model.access.csv',
        'views/res_config_settings_views.xml',
        'views/website_templates.xml',
        'views/emmerxion_ai_views.xml',
        'views/emmerxion_ai_knowledge_views.xml',
        'views/emmerxion_ai_conversation_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'emmerxion_ai_custom/static/src/css/style.css',
            'emmerxion_ai_custom/static/src/js/script.js',
        ],
    },
    'demo': [],
}