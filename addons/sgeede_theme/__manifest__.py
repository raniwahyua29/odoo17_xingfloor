# -*- coding: utf-8 -*-
{
    'name': 'SGEEDE Theme',
    'version': '1.0',
    'category': 'Customizations',
    'summary': 'SGEEDE personalized theme.',
    'author': 'SGEEDE',
    'description': '''
        Fully rebranded SGEEDE theme, applied in both backend and frontend.
    ''',
    'depends': ['base', 'web', 'mail', 'web_enterprise', 'sgeede_rebrand'],
    'data': [
        'views/webclient_templates.xml'
    ],
    'auto_install': ['web'],
    'assets': {
        'web._assets_primary_variables': [
            ('before', 'web_enterprise/static/src/scss/primary_variables.scss', 'sgeede_theme/static/src/scss/primary_variables.scss'),
        ],
        'web.assets_frontend': [
           'sgeede_theme/static/src/scss/base_frontend.scss',
           'sgeede_theme/static/src/scss/website.scss'
        ],
        'web.assets_backend': [
          'sgeede_theme/static/src/scss/webclient_layout.scss',
          'sgeede_theme/static/src/scss/list_renderer.scss',
          'sgeede_theme/static/src/scss/form_controller.scss',
          'sgeede_theme/static/src/scss/form_renderer.scss',
          'sgeede_theme/static/src/scss/kanban_controller.scss',
          'sgeede_theme/static/src/js/*.js',
          'sgeede_theme/static/src/xml/*.xml'
        ],
    },
    'installable': True,
    'license': 'OEEL-1',
}
