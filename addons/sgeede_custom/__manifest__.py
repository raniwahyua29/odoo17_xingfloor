{
    'name': 'SGEEDE Custom',
    'version': '1.0',
    'category': 'Custom',
    'summary': 'SGEEDE custom modification.',
    'author': 'SGEEDE',
    'license': 'LGPL-3',
    'description': '''
        SGEEDE custom modification.
    ''',
    'depends': ['web', 'approvals', 'account', 'hr_contract', 'project', 'room', 'sgeede_website'],
    'data': [
        'data/data.xml',
        'data/ir_cron.xml',
        'security/sgeede_security.xml',
        'security/ir.model.access.csv',
        'views/project_views.xml',
        'views/res_company_views.xml',
        'views/account_move_views.xml',
        'views/hr_employee_views.xml',
        'views/approval_request_views.xml',
        'views/room_booking_views.xml',
        'views/sgeede_aws_server_views.xml',
        'views/res_partner_views.xml',
        'views/sgeede_server_views.xml',
        'views/sgeede_account_report_views.xml',
        'views/sale_subscription_views.xml',
        'views/res_config_settings_view.xml',
        'wizard/sgeede_sync_invoice_views.xml',
        'wizard/sgeede_contract_views.xml',
        'wizard/sgeede_project_views.xml',
        'wizard/sgeede_sync_server_views.xml',
        'wizard/sgeede_sync_journal_entry_views.xml',
        'wizard/sgeede_sync_aws_server_views.xml',

        'views/sgeede_menu.xml',
    ],
    'assets': {
        'room.assets_room_booking': [
            'web/static/lib/select2/select2.css',
            'web/static/lib/select2-bootstrap-css/select2-bootstrap.css',
            'sgeede_custom/static/src/room_booking/room_booking.scss',
            'sgeede_custom/static/src/room_booking/**/*',
        ]
    },
    'demo': [],
}
