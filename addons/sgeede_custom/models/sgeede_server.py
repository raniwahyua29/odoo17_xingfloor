from odoo import api, fields, models, tools, _

class SgeedeServer(models.Model):
    _name = "sgeede.server"
    _order = "name"

    name = fields.Char('Name')
    base_url = fields.Char('Base URL')
    database_name = fields.Char('Database Name')
    username_key = fields.Char('Username')
    password_key = fields.Char('Password')
    company_id = fields.Many2one('res.company', 'Company')
    apply_lock_date = fields.Boolean('Lock Dates', default=True)
    apply_profit_and_loss = fields.Boolean('Profit & Loss')
    apply_balance_sheet = fields.Boolean('Balance Sheet')
    version = fields.Integer('Ver', default=16)
    sync_company_id = fields.Integer('Company ID')

class SgeedeServerApiLog(models.Model):
    _name = "sgeede.server.api.log"
    _rec_name = "name"
    _order = "date_update desc"

    name = fields.Char('Name')
    date_update = fields.Datetime('Update Date')
    state = fields.Selection([('success', 'Success'), ('partial', 'Partial'), ('failed', 'Failed')], string='Status', compute='_compute_state', store=True)
    log_line_ids = fields.One2many('sgeede.server.api.log.line', 'log_id', string='Logs')

    @api.depends('log_line_ids.state')
    def _compute_state(self):
        for log in self:
            states = log.log_line_ids.mapped('state')
            if all(state == 'success' for state in states):
                log.state = 'success'
            elif all(state == 'failed' for state in states):
                log.state = 'failed'
            else:
                log.state = 'partial'

class SgeedeServerApiLogLine(models.Model):
    _name = "sgeede.server.api.log.line"

    log_id = fields.Many2one('sgeede.server.api.log', string='Log')
    server_id = fields.Many2one('sgeede.server', string='Server')
    state = fields.Selection([('success', 'Success'), ('failed', 'Failed')], string='Status')
    response_message = fields.Text('Response')