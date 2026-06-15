from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import datetime
from dateutil.relativedelta import relativedelta
from num2words import num2words

class XfGenerateOutstandingBalanceReport(models.TransientModel):
  _name = "xf.generate.outstanding.balance.report.wizard"
  _description = 'Xingfloor Generate Outstanding Report Wizard'

  start_date = fields.Date('Start Date')
  end_date = fields.Date('End Date')
  invoice_ids = fields.Many2many('account.move', 'xf_outstanding_report_invoice_rel','xf_outstanding_report_wiz_id','invoice_id')
  report_type = fields.Selection([
    ("salesperson", "Salesperson"),
    ("summary", "Summary"),
  ], default=False)
  xf_ouststanding_reportline_wiz_ids = fields.One2many('xf.generate.outstanding.balance.line.report.wizard', 'xf_generate_outstanding_report_wiz_id')
  company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
  partner_id = fields.Many2one('res.partner', string="Customer")
  today_date = fields.Datetime('Today Date', default=lambda self: fields.Datetime.now())
  salesperson_id = fields.Many2one('res.users', 'Salesperson')
  include_rebate = fields.Boolean('Include Rebate')
  is_salesperson = fields.Boolean('Is Salesperson')
  salesperson_ids = fields.Many2many('res.users', 'outstanding_salesperson_rel','outstanding_id','salesperson_id', string="Salespersons", domain=lambda self: self._get_domain_salespersons())

  def _get_domain_salespersons(self):
    users = self.env['res.users'].sudo().search([('xf_user_type_ids.type','in',['salesperson'])])
    domain = []
    if users:
      domain = [('id','=',users.ids)]
    return domain



  def _get_partner_domain(self):
    domain = []
    user_type = self.env.user.xf_user_type_ids.mapped('type')
    if user_type and 'salesperson' in user_type:
      partner = self.env['res.partner']
      child_ids = self.env['res.partner'].sudo().search([
        ('has_salesperson', '=', True),
        ('salesperson_ids', 'in', [self.env.user.id])
      ])
      parent_ids = child_ids.mapped('parent_id.id')
      parents = self.env['res.partner'].sudo().search([
        ('salesperson_ids', '=', False),
        ('company_type', '=', 'person')
      ])
      partner_list = list(set(parent_ids + parents.ids + child_ids.ids))
      domain = [('id', 'in', partner_list)]
    return domain


  def _get_lines(self, partner):
    start_date = self.start_date.strftime('%Y-%m-%d')
    end_date = self.end_date.strftime('%Y-%m-%d')
    invoices = self.env['account.move'].sudo().search([
      ('partner_id','=',partner.id),
      ('company_id','=',self.env.company.id),
      ('invoice_date','>=',start_date),
      ('invoice_date','<=',end_date),
      ('move_type','=','out_invoice'),
      ('state','=','posted')
    ])
    grouped_data = {
      'value': [], 
      'total_balance': 0, 
      'more_than_150_days': 0,
      '121_to_150_days': 0,
      '91_to_120_days': 0,
      '61_to_90_days': 0,
      '31_to_60_days': 0,
      'current': 0,
    }
    debit = 0
    credit = 0
    balance = debit - credit
    for inv in invoices:
      invoice_date = inv.invoice_date.strftime('%d/%m/%Y')
      description = inv.jobsite_address
      debit = 0
      credit = 0
      
      for line in inv.line_ids:
        debit += line.debit
      balance += debit - credit
      
      inv_balance = debit - credit
      invoice_age = (datetime.strptime(end_date, '%Y-%m-%d').date() - inv.invoice_date).days
      if invoice_age > 150:
        grouped_data['more_than_150_days'] += inv_balance
      elif 121 <= invoice_age <= 150:
        grouped_data['121_to_150_days'] += inv_balance
      elif 91 <= invoice_age <= 120:
        grouped_data['91_to_120_days'] += inv_balance
      elif 61 <= invoice_age <= 90:
        grouped_data['61_to_90_days'] += inv_balance
      elif 31 <= invoice_age <= 60:
        grouped_data['31_to_60_days'] += inv_balance
      elif invoice_age <= 30:
        grouped_data['current'] += inv_balance

      grouped_data['value'].append({
        'date': invoice_date,
        'ref_no': inv.name,
        'description': description,
        'debit': debit,
        'credit': credit,
        'balance': balance
      })

      if inv.invoice_payments_widget:
        content = inv.invoice_payments_widget.get('content', [])
        for ctn in content:
          debit = 0
          credit = 0
          move_id = ctn.get('move_id')
          entry = self.env['account.move'].browse(move_id)
          for line in entry.line_ids:
            credit += line.credit
          balance += debit - credit

          inv_balance = debit - credit
          entry_age = (datetime.strptime(end_date, '%Y-%m-%d').date() - entry.invoice_date).days
          if entry_age > 150:
            grouped_data['more_than_150_days'] += inv_balance
          elif 121 <= entry_age <= 150:
            grouped_data['121_to_150_days'] += inv_balance
          elif 91 <= entry_age <= 120:
            grouped_data['91_to_120_days'] += inv_balance
          elif 61 <= entry_age <= 90:
            grouped_data['61_to_90_days'] += inv_balance
          elif 31 <= entry_age <= 60:
            grouped_data['31_to_60_days'] += inv_balance
          elif entry_age <= 30:
            grouped_data['current'] += inv_balance

          journal_name = ctn.get('journal_name', '')
          description = f"{journal_name}, {entry.name}"
          ref_no = ctn.get('ref', '')
          if '(' in ref_no:
            ref_no = ref_no.split('(')[0]

          entry_date = entry.invoice_date.strftime('%d/%m/%Y')
          grouped_data['value'].append({
            'date': entry_date,
            'ref_no': ref_no,
            'description': description,
            'debit': debit,
            'credit': credit,
            'balance': balance
          })

    grouped_data['total_balance'] = balance
    return grouped_data

  def _get_total_balance_string(self, total):
    total_balance = round(total, 2)
    whole = int(total_balance)
    cents = int(round((total_balance - whole) * 100))

    whole_words = num2words(whole).replace('-', ' ').replace(',', '').upper()
    cents_words = num2words(cents).replace('-', ' ').replace(',', '').upper()

    total_balance_str = f"{whole_words} AND CENTS {cents_words} ONLY"
    return total_balance_str


  @api.model
  def default_get(self, fields_list):
    res = super(XfGenerateOutstandingBalanceReport, self).default_get(fields_list)
    today = datetime.now()
    first_day = today.replace(day=1)
    last_day = first_day + relativedelta(months=1, days=-1)
    
    is_salesperson = False
    user_type = self.env.user.xf_user_type_ids.mapped('type')
    if user_type and 'salesperson' in user_type:
      is_salesperson = True

    res.update({
      'start_date': first_day.date(),
      'end_date': last_day.date(),
      'salesperson_id': self.env.user.id,
      'is_salesperson': is_salesperson,
      'include_rebate': True if is_salesperson else False,
      'include_rebate': True
    })
    return res

  def _get_invoices(self):
    invoices = self.env['account.move'].sudo().search([
      ('state','=','posted'),
      ('invoice_date','>=',self.start_date),
      ('invoice_date','<=',self.end_date),
      ('move_type','=','out_invoice'),
      ('payment_state','not in', ['in_payment','paid'])
    ])
  
    return invoices

  def _get_soa_salesperson_values(self):
    domain = [
      ('state','=','posted'),
      ('invoice_date','>=',self.start_date),
      ('invoice_date','<=',self.end_date),
      ('move_type','=','out_invoice'),
      ('payment_state','not in',['paid']),
    ]

    user_type = self.env.user.xf_user_type_ids.mapped('type')
    if 'salesperson' not in user_type:
      domain.append(('invoice_user_id', 'in', self.salesperson_ids.ids))
    else:
      domain.append(('invoice_user_id', '=', self.env.user.id))

    invoices = self.env['account.move'].sudo().search(domain)

    grouped_data = {}
    for inv in invoices:
      partner = inv.partner_id.name
      if inv.partner_id.parent_id:
        partner = inv.partner_id.parent_id.name
      if partner not in grouped_data:
        grouped_data[partner] = []

      invoice_date = inv.invoice_date
      if invoice_date:
        invoice_date = invoice_date.strftime('%d/%m/%Y')
      invoice_date_due = inv.invoice_date_due
      if invoice_date_due:
        invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')

      cn_amount = 0
      credit_notes = self.env['account.move'].sudo().search([
        ('state','=','posted'),
        ('partner_id','=',inv.partner_id.id),
        ('move_type','=','out_refund'),
      ])
      for cn in credit_notes:
        if cn.invoice_payments_widget:
          widget = cn.invoice_payments_widget
          content = widget['content'] if 'content' in widget else False
          for ct in content:
            if ct.get('amount') and ct.get('move_id') and ct['move_id'] == inv.id:
              cn_amount += ct['amount']
          else:
            pass
        else:
          pass

      payment_amount = 0
      if inv.payment_state in ['in_payment','paid','partial']:
        widget = inv.invoice_payments_widget
        content = widget['content'] if 'content' in widget else False
        for pay in content:
          print(pay, 'pay===================')
          if pay.get('amount') and pay.get('move_id'):
            payment_amount += pay['amount']
            print(inv.id, 'inv ID===================')
            print('MASUK ? ???????????????????')

      current_paid = 0
      if inv.payment_state not in ['in_payment','paid','partial']:
        payments = self.env['account.payment'].sudo().search([
          ('state','=','posted'),
          ('move_id','=',inv.id),
          ('company_id','=',self.env.company.id)
        ])
        for payment in payments:
          current_paid += payment.amount

      get_rebate_account = self.env.company.xf_rebate_account_id.id if self.env.company.xf_rebate_account_id else False
      rebate_amount = 0
      if get_rebate_account:
        rebate_lines = inv.invoice_line_ids.filtered(lambda x: x.account_id.id == get_rebate_account)
        get_rebate_amt = rebate_lines.mapped('price_unit')
        for rb in rebate_lines:
          rebate_amount += rb.price_unit

      amount = 0
      line_ids = inv.line_ids
      if self.include_rebate:
        line_ids = inv.line_ids.filtered(lambda x: x.account_id.id != get_rebate_account)

      for amt in line_ids:
        amount += amt.debit

      # if not self.include_rebate:
      # 	amount_tax = inv.amount_tax_signed
      # 	inv_amount = inv.amount_untaxed_signed + rebate_amount
      # 	amount = inv_amount + amount_tax

      print('payment_amount: ', payment_amount, '==============')
      # payment_amount = current_paid

      balance = inv.amount_residual_signed
      if payment_amount == 0:
        balance = amount

      today = fields.Date.context_today(self)
      days_left = 0
      is_days_overdue = False

      if inv.invoice_date_due:
          days_left = (inv.invoice_date_due - today).days
          is_days_overdue = days_left < 0

      print('amount: ', amount, '=============')
      print('balance: ', balance, '=============')
      grouped_data[partner].append({
        'invoice_date': invoice_date,
        'invoice_date_due': invoice_date_due,
        'name': inv.name,
        'description': inv.jobsite_address,
        'agent': inv.invoice_user_id.name,
        'amount': float(amount),
        'cn': float(cn_amount),
        'payment_amount': float(payment_amount),
        'amount_residual_signed': float(inv.amount_residual_signed),
        'balance': float(balance),
        'currency_id': inv.currency_id.name,
        'customer_code': inv.partner_id.customer_code,
        'current_paid': float(current_paid),
        'days_left': days_left,
        'is_days_overdue': is_days_overdue,
      })

    for partner, invoices_list in grouped_data.items():
        invoices_list.sort(key=lambda x: datetime.strptime(x['invoice_date'], '%d/%m/%Y') if x['invoice_date'] else datetime.max)

    grouped_data = dict(sorted(grouped_data.items(), key=lambda x: x[0]))

    return grouped_data

  def _get_values(self):
   
    domain = [
      ('state','=','posted'),
      ('invoice_date','>=',self.start_date),
      ('invoice_date','<=',self.end_date),
      ('move_type','=','out_invoice'),
      ('payment_state','not in',['paid']),
    ]
  
    user_type = self.env.user.xf_user_type_ids.mapped('type')
    
    if self.partner_id:
      domain.append(('partner_id.id', '=', self.partner_id.id))
   
    if 'salesperson' in user_type and 'admin' not in user_type and not self.env.user.has_group('base.group_system'):
      domain.append(('invoice_user_id.id', '=', self.salesperson_id.id))
      
    invoices = self.env['account.move'].sudo().search(domain)
  
    grouped_data = {}
    for inv in invoices:
      partner = inv.partner_id.name
      if inv.partner_id.parent_id:
        partner = inv.partner_id.parent_id.name
      if partner not in grouped_data:
        grouped_data[partner] = []

      invoice_date = inv.invoice_date
      if invoice_date:
        invoice_date = invoice_date.strftime('%d/%m/%Y')
      invoice_date_due = inv.invoice_date_due
      if invoice_date_due:
        invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')

      cn_amount = 0
      credit_notes = self.env['account.move'].sudo().search([
        ('state','=','posted'),
        ('partner_id','=',inv.partner_id.id),
        ('move_type','=','out_refund'),
      ])
      for cn in credit_notes:
        if cn.invoice_payments_widget:
          widget = cn.invoice_payments_widget
          content = widget['content'] if 'content' in widget else False
          for ct in content:
            if ct.get('amount') and ct.get('move_id') and ct['move_id'] == inv.id:
              cn_amount += ct['amount']
          else:
            pass
        else:
          pass

      payment_amount = 0
      if inv.payment_state in 'in_payment':
        widget = cn.invoice_payments_widget
        content = widget['content'] if 'content' in widget else False
        for pay in content:
          if pay.get('amount') and pay.get('move_id') and pay.get('move_id') == inv.id:
            payment_amount += pay['amount']

      current_paid = 0
      if inv.payment_state not in ['in_payment','paid']:
        payments = self.env['account.payment'].sudo().search([
          ('state','=','posted'),
          ('move_id','=',inv.id),
          ('company_id','=',self.env.company.id)
        ])
        for payment in payments:
          current_paid += payment.amount

      amount = inv.amount_total_signed
      if not self.include_rebate:
        amount_tax = inv.amount_tax_signed
        inv_amount = inv.amount_untaxed_signed + inv.rebate_amount
        amount = inv_amount + amount_tax

      balance = inv.amount_residual_signed
      if payment_amount == 0:
        balance = amount

      today = fields.Date.context_today(self)
      days_left = 0
      is_days_overdue = False

      if inv.invoice_date_due:
          days_left = (inv.invoice_date_due - today).days
          is_days_overdue = days_left < 0

      grouped_data[partner].append({
        'invoice_date': invoice_date,
        'invoice_date_due': invoice_date_due,
        'name': inv.name,
        'description': inv.jobsite_address,
        'agent': inv.invoice_user_id.name,
        'amount': float(amount),
        'cn': float(cn_amount),
        'payment_amount': float(payment_amount),
        'amount_residual_signed': float(inv.amount_residual_signed),
        'balance': float(balance),
        'currency_id': inv.currency_id.name,
        'customer_code': inv.partner_id.customer_code,
        'current_paid': float(current_paid),
        'days_left': days_left,
        'is_days_overdue': is_days_overdue,
      })

    for partner, invoices_list in grouped_data.items():
        invoices_list.sort(key=lambda x: datetime.strptime(x['invoice_date'], '%d/%m/%Y') if x['invoice_date'] else datetime.max)

    grouped_data = dict(sorted(grouped_data.items(), key=lambda x: x[0]))
    
    return grouped_data


  def action_print_soa_xlsx(self):
    user_type = self.env.user.xf_user_type_ids.mapped('type')
    if user_type and 'salesperson' in user_type and self.report_type == 'summary':
      raise ValidationError("Sorry, you are not allowed to print by summary")
    invoices = self._get_invoices()
    self.invoice_ids = invoices
    return self.env.ref('xingfloor_custom.xf_outstanding_balance_report_xlsx_action').report_action(self)

  def action_print_soa_pdf(self):
    user_type = self.env.user.xf_user_type_ids.mapped('type')
    
    if self.env.context.get('from_partner'):
      if user_type and 'admin' not in user_type and 'salesperson' not in user_type and self.report_type == 'summary' and not self.env.user.has_group('base.group_system'):
        raise ValidationError("Sorry, you are not allowed to print by summary")
    else:
      if user_type and 'salesperson' in user_type and self.report_type == 'summary':
        raise ValidationError("Sorry, you are not allowed to print by summary")
      
    report_action = self.env.ref('xingfloor_custom.os_outstanding_balance_pdf_report_action').report_action(self)
    report_action.update({'close_on_report_download':False})
    return report_action

  def action_view_invoices(self):
    user_type = self.env.user.xf_user_type_ids.mapped('type')
    if user_type and 'salesperson' in user_type and self.report_type == 'summary':
      raise ValidationError("Sorry, you are not allowed to print by summary")
    invoices = self._get_invoices()
    action = {
      'type': 'ir.actions.act_window',
      'name': 'Invoices of SOA Report',
      'res_model': 'account.move',
      'view_mode': 'tree,form',  # Tree first, then Form
      'target': 'current',
      'domain': [('id', 'in', invoices.ids)],
      'context': {}
    }

    if len(invoices) == 1:
      action.update({'view_mode': 'form', 'res_id': invoices.id})

    if self.report_type == 'salesperson':
      action.update({'context': {'group_by': 'invoice_user_id', 'expand': 1}})

    return action


  @api.onchange('report_type','end_date')
  def onchange_report_type(self):
    user_type = self.env.user.xf_user_type_ids.mapped('type')
    if self.report_type != False and user_type and 'salesperson' not in user_type and self.end_date:
      invoices = self._get_invoices()
      lines = []
      for inv in invoices:
        invoice_date = inv.invoice_date
        if invoice_date:
          invoice_date = invoice_date.strftime('%d/%m/%Y')

        invoice_date_due = inv.invoice_date_due
        if invoice_date_due:
          invoice_date_due = invoice_date_due.strftime('%d/%m/%Y')

        today_date = datetime.today()
        expiry_days = (today_date.date() - inv.invoice_date).days
        is_due = False
        if inv.invoice_date_due and today_date and inv.invoice_date_due < today_date.date():
          expiry_days_from_duedate = (today_date.date() - inv.invoice_date).days
          company = self.env.company
          if company and expiry_days_from_duedate > company.xf_soa_range_due_date:
            is_due = True

        amount_before_rebate = 0
        # get_rebate_account = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_rebate_account_id'))
        get_rebate_account = self.env.company.xf_rebate_account_id.id if self.env.company.xf_rebate_account_id else False
        if get_rebate_account:
          invlines = inv.invoice_line_ids.filtered(lambda x: x.account_id.id != get_rebate_account)
          for line in invlines:
            amount_before_rebate += line.price_total
        else:
          amount_before_rebate = inv.amount_total_signed

        values = {
          'salesperson_id': inv.invoice_user_id.id,
          'invoice_date': inv.invoice_date,
          'invoice_date_due': inv.invoice_date_due,
          'partner_id': inv.partner_id.id,
          'jobsite_address': inv.jobsite_address,
          'invoice_name': inv.name,
          'invoice_amount': inv.amount_total_signed,
          'invoice_amount_before_rebate': amount_before_rebate,
          'outstanding_amount': inv.amount_residual_signed,
          'payment_term_id': inv.invoice_payment_term_id.id,
          'expiry_date': expiry_days,
          'currency_id': inv.currency_id.id,
          'is_due': is_due
        }
        lines.append((0,0,values))

      self.update({'xf_ouststanding_reportline_wiz_ids': False})
      self.update({'xf_ouststanding_reportline_wiz_ids': lines})
    else:
      self.update({'xf_ouststanding_reportline_wiz_ids': False})


class XfGenerateOutstandingBalanceLineReport(models.TransientModel):
  _name = "xf.generate.outstanding.balance.line.report.wizard"
  _description = 'Xingfloor Generate Outstanding Line Report Wizard'
  _order = "salesperson_id, invoice_date"

  xf_generate_outstanding_report_wiz_id = fields.Many2one('xf.generate.outstanding.balance.report.wizard')
  invoice_date = fields.Date('Invoice Date')
  invoice_name = fields.Char('Inv No.')
  partner_id = fields.Many2one('res.partner', 'Cust Name')
  jobsite_address = fields.Text('Jobsite Address')
  invoice_amount = fields.Monetary('Inv Amount')
  invoice_amount_before_rebate = fields.Monetary('Inv Amount Before Rebate')
  outstanding_amount = fields.Monetary('Outstanding')
  payment_term_id = fields.Many2one('account.payment.term', 'Payment Terms')
  expiry_date = fields.Integer('Expiry Date')
  invoice_date_due = fields.Date('Invoice Date Due')
  salesperson_id = fields.Many2one('res.users', 'Salesperson')
  company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
  currency_id = fields.Many2one('res.currency', 'Currency')
  is_due = fields.Boolean('Is Due')
