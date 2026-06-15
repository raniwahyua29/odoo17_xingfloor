import calendar

from odoo import fields, models, api
from datetime import timedelta, datetime, date
from dateutil.relativedelta import relativedelta
from xlsxwriter.utility import xl_range
from xlsxwriter.utility import xl_rowcol_to_cell
import calendar
from odoo.tools.misc import DEFAULT_SERVER_DATE_FORMAT
from odoo.exceptions import RedirectWarning, UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)

class XfOutstandingBalanceReportXlsx(models.AbstractModel):
  _name = 'report.xingfloor_custom.xf_outstanding_balance_report_xlsx'
  _description = 'Xingfloor Outstanding Balance Report Xlsx'
  _inherit = 'report.report_xlsx.abstract'


  def generate_xlsx_report(self, workbook, data, wizard):
    for obj in wizard:
      if obj.report_type == 'salesperson':
        grouped_data = {}
        invoice_ids = obj.invoice_ids.filtered(lambda x: x.invoice_user_id.id == self.env.user.id)
        print('invoice_ids: ', invoice_ids, '============')
        for inv in invoice_ids:
          salesperson = inv.invoice_user_id.name
          if salesperson not in grouped_data:
            grouped_data[salesperson] = []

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
          if get_rebate_account and inv.is_rebate and inv.rebate_amount > 0:
            invlines = inv.invoice_line_ids.filtered(lambda x: x.account_id.id != get_rebate_account)
            for line in invlines:
              amount_before_rebate += line.price_total
          else:
            amount_before_rebate = inv.amount_total_signed


          grouped_data[salesperson].append({
            'invoice_date': invoice_date,
            'partner_id': inv.partner_id.name,
            'name': inv.name,
            'jobsite_address': inv.jobsite_address,
            'amount_total_signed': inv.amount_total_signed,
            'amount_tax_signed': inv.amount_tax_signed,
            'amount_untaxed_signed': inv.amount_untaxed_signed,
            'rebate_amount': inv.rebate_amount,
            'is_rebate': inv.is_rebate,
            'outstanding': inv.amount_residual_signed,
            'payment_term_id': inv.invoice_payment_term_id.name,
            'invoice_date_due': invoice_date_due,
            'expiry_days': expiry_days,
            'is_due': is_due,
            'amount_before_rebate': amount_before_rebate
          })
        
          grouped_data = dict(sorted(grouped_data.items(), key=lambda x: x[0]))

        for salesperson, items in grouped_data.items():
          numbering = 0
          sheet = workbook.add_worksheet(salesperson)
          sheet.set_landscape()
          link = 0

          sheet.set_row(0, 25)
          sheet.set_row(1, 25)
          sheet.set_row(4, 20)
          sheet.set_row(3, 35)
          sheet.set_column('A:A', 10)
          sheet.set_column('B:B', 15)
          sheet.set_column('C:C', 15)
          sheet.set_column('D:D', 20)
          sheet.set_column('E:E', 15)
          sheet.set_column('F:F', 15)
          sheet.set_column('G:G', 15)
          sheet.set_column('H:H', 10)
          sheet.set_column('I:I', 10)

          title1 = workbook.add_format()
          title1.set_bold()
          # title1.set_border(1)
          title1.set_align('center')
          title1.set_align('vcenter')
          title1.set_text_wrap()
          title1.set_font_size(11)
          title1.set_underline(1)
          title2 = workbook.add_format({'fg_color':'#95003a', 'font_color': '#FFFFFF','font_name': 'Montserrat Medium'})
          title2.set_font_size(10)
          title2.set_align('left')
          title2.set_align('vcenter')
          title2.set_text_wrap()
          title2.set_align('Arial')
          title2.set_bold()
          title3 = workbook.add_format()
          title3.set_bold()
          title3.set_border(1)
          title3.set_align('left')
          title3.set_align('vcenter')
          title3.set_text_wrap()
          title3.set_font_size(10)
          title4 = workbook.add_format()
          title4.set_bold()
          title4.set_align('center')
          title4.set_align('vcenter')
          title4.set_text_wrap()
          title4.set_font_size(8)
          title4.set_top(1)
          title4.set_bottom(1)
          content1 = workbook.add_format()
          # content1.set_border(1)
          content1.set_align('center')
          content1.set_align('vcenter')
          content1.set_text_wrap()
          content1.set_font_size(8)
          content2 = workbook.add_format()
          content2.set_border(1)
          content2.set_align('left')
          content2.set_align('vcenter')
          content2.set_text_wrap()
          content2.set_font_size(8)
          content3 = workbook.add_format()
          # content3.set_border(1)
          content3.set_align('right')
          content3.set_align('vcenter')
          content3.set_text_wrap()
          content3.set_font_size(8)
          content3_red = workbook.add_format()
          # content3.set_border(1)
          content3_red.set_align('right')
          content3_red.set_align('vcenter')
          content3_red.set_text_wrap()
          content3_red.set_font_size(8)
          content3_red.set_font_color('red')
          content_red = workbook.add_format()
          content_red.set_align('center')
          content_red.set_align('vcenter')
          content_red.set_text_wrap()
          content_red.set_font_size(8)
          content_red.set_font_color('red')
          table_currency_idr = workbook.add_format({'align': 'right','border':0, 'font_size':8, 'valign': 'vcenter','font_color': 'black'})
          table_currency_idr.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')

          period_from = wizard.start_date.strftime('%d/%m/%Y')
          period_to = wizard.end_date.strftime('%d/%m/%Y')

          month_txt = f'Period: {period_from} - {period_to}'

          x = 0
          y = 0

          company = self.env.company
          if company.xf_report_xlsx_header and company.xf_soa_report_xlsx_details:
            details = f"{salesperson} - {company.xf_soa_report_xlsx_details} ({month_txt})"
            sheet.merge_range('A1:I1', company.xf_report_xlsx_header, title1)
            sheet.merge_range('A2:I2', details, title1)
          else:
            details = f"{salesperson} - DEBTORS OUTSTANDING BALANCE REPORT ({month_txt})"
            sheet.merge_range('A1:I1', 'XING TEK FLOORING PTE LTD', title1)
            sheet.merge_range('A2:I2', details, title1)

          x = 0
          y += 3
          
          # write to cell
          sheet.write(y, x, 'Inv' + '\n' + 'Date', title4)
          x += 1
          sheet.write(y, x, 'Customer Name', title4)
          x += 1
          sheet.write(y, x, 'Inv No.', title4)
          x += 1
          sheet.write(y, x, 'Jobsite Address', title4)
          x += 1
          sheet.write(y, x, 'Inv Amount', title4)
          x += 1
          sheet.write(y, x, 'Inv Amount' + '\n' + 'Before Rebate', title4)
          x += 1
          sheet.write(y, x, 'Outstanding', title4)
          x += 1
          sheet.write(y, x, 'Payment Terms', title4)
          x += 1
          sheet.write(y, x, 'Expiry' + '\n' + 'Date', title4)
          x += 1

          x = 0
          y = 4

          for data in items:
            numbering += 1

            invoice_date = data.get('invoice_date') if data.get('invoice_date') else ''
            customer_name = data.get('partner_id') if data.get('partner_id') else ''
            name = data.get('name') if data.get('name') else ''
            jobsite_address = data.get('jobsite_address') if data.get('jobsite_address') else ''
            amount_total_signed = data.get('amount_total_signed') if data.get('amount_total_signed') else '0'
            amount_before_rebate = data.get('amount_before_rebate') if data.get('amount_before_rebate') else '0'
            outstanding = data.get('outstanding') if data.get('outstanding') else '0'
            invoice_payment_term_id = data.get('payment_term_id') if data.get('payment_term_id') else ''
            invoice_date_due = data.get('invoice_date_due') if data.get('invoice_date_due') else ''
            expiry_days = data.get('expiry_days') if data.get('expiry_days') else '0'
            is_due = data.get('is_due') if data.get('is_due') == True else False

            if is_due == True:
              #Invoice date
              sheet.write(y, x, invoice_date, content_red)
              x += 1
              
              #Customer Name
              sheet.write(y, x, customer_name, content_red)
              x += 1

              #Invoice No
              sheet.write(y, x, name, content_red)
              x += 1

              #Jobsite Address
              sheet.write(y, x, jobsite_address, content_red)
              x += 1

              #Invoice Amount
              sheet.write(y, x, amount_total_signed, content3_red)
              x += 1

              #Amount before rebate
              sheet.write(y, x, amount_before_rebate, content3_red)
              x += 1

              #Outstanding
              sheet.write(y, x, outstanding, content3_red)
              x += 1

              #Payment Terms
              sheet.write(y, x, invoice_payment_term_id, content_red)
              x += 1

              #Expiry date
              sheet.write(y, x, expiry_days, content_red)
              x += 1
            else:
              #Invoice date
              sheet.write(y, x, invoice_date, content1)
              x += 1
              
              #Customer Name
              sheet.write(y, x, customer_name, content1)
              x += 1

              #Invoice No
              sheet.write(y, x, name, content1)
              x += 1

              #Jobsite Address
              sheet.write(y, x, jobsite_address, content1)
              x += 1

              #Invoice Amount
              sheet.write(y, x, amount_total_signed, content3)
              x += 1

              #Amount before rebate
              sheet.write(y, x, amount_before_rebate, content3)
              x += 1

              #Outstanding
              sheet.write(y, x, outstanding, content3)
              x += 1

              #Payment Terms
              sheet.write(y, x, invoice_payment_term_id, content1)
              x += 1

              #Expiry date
              sheet.write(y, x, expiry_days, content1)
              x += 1

            x = 0
            y += 1

      else:
        numbering = 0
        sheet = workbook.add_worksheet('Summary')
        sheet.set_landscape()
        link = 0

        sheet.set_row(0, 25)
        sheet.set_row(1, 25)
        sheet.set_row(4, 20)
        sheet.set_row(3, 35)
        sheet.set_column('A:A', 10)
        sheet.set_column('B:B', 15)
        sheet.set_column('C:C', 15)
        sheet.set_column('D:D', 20)
        sheet.set_column('E:E', 15)
        sheet.set_column('F:F', 15)
        sheet.set_column('G:G', 15)
        sheet.set_column('H:H', 10)
        sheet.set_column('I:I', 10)

        title1 = workbook.add_format()
        title1.set_bold()
        # title1.set_border(1)
        title1.set_align('center')
        title1.set_align('vcenter')
        title1.set_text_wrap()
        title1.set_font_size(11)
        title1.set_underline(1)
        title2 = workbook.add_format({'fg_color':'#95003a', 'font_color': '#FFFFFF','font_name': 'Montserrat Medium'})
        title2.set_font_size(10)
        title2.set_align('left')
        title2.set_align('vcenter')
        title2.set_text_wrap()
        title2.set_align('Arial')
        title2.set_bold()
        title3 = workbook.add_format()
        title3.set_bold()
        title3.set_border(1)
        title3.set_align('left')
        title3.set_align('vcenter')
        title3.set_text_wrap()
        title3.set_font_size(10)
        title4 = workbook.add_format()
        title4.set_bold()
        title4.set_align('center')
        title4.set_align('vcenter')
        title4.set_text_wrap()
        title4.set_font_size(8)
        title4.set_top(1)
        title4.set_bottom(1)
        content1 = workbook.add_format()
        # content1.set_border(1)
        content1.set_align('center')
        content1.set_align('vcenter')
        content1.set_text_wrap()
        content1.set_font_size(8)
        content2 = workbook.add_format()
        content2.set_border(1)
        content2.set_align('left')
        content2.set_align('vcenter')
        content2.set_text_wrap()
        content2.set_font_size(8)
        content3 = workbook.add_format()
        # content3.set_border(1)
        content3.set_align('right')
        content3.set_align('vcenter')
        content3.set_text_wrap()
        content3.set_font_size(8)
        content3_red = workbook.add_format()
        # content3.set_border(1)
        content3_red.set_align('right')
        content3_red.set_align('vcenter')
        content3_red.set_text_wrap()
        content3_red.set_font_size(8)
        content3_red.set_font_color('red')
        content_red = workbook.add_format()
        content_red.set_align('center')
        content_red.set_align('vcenter')
        content_red.set_text_wrap()
        content_red.set_font_size(8)
        content_red.set_font_color('red')
        table_currency_idr = workbook.add_format({'align': 'right','border':0, 'font_size':8, 'valign': 'vcenter','font_color': 'black'})
        table_currency_idr.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')

        period_from = wizard.start_date.strftime('%d/%m/%Y')
        period_to = wizard.end_date.strftime('%d/%m/%Y')

        month_txt = f'Period: {period_from} - {period_to}'

        x = 0
        y = 0

        company = self.env.company
        if company.xf_report_xlsx_header and company.xf_soa_report_xlsx_details:
          details = f"Summary - {company.xf_soa_report_xlsx_details} ({month_txt})"
          sheet.merge_range('A1:I1', company.xf_report_xlsx_header, title1)
          sheet.merge_range('A2:I2', details, title1)
        else:
          details = f"Summary - DEBTORS OUTSTANDING BALANCE REPORT ({month_txt})"
          sheet.merge_range('A1:I1', 'XING TEK FLOORING PTE LTD', title1)
          sheet.merge_range('A2:I2', details, title1)

        x = 0
        y += 3
        
        # write to cell
        sheet.write(y, x, 'Inv' + '\n' + 'Date', title4)
        x += 1
        sheet.write(y, x, 'Customer Name', title4)
        x += 1
        sheet.write(y, x, 'Inv No.', title4)
        x += 1
        sheet.write(y, x, 'Jobsite Address', title4)
        x += 1
        sheet.write(y, x, 'Inv Amount', title4)
        x += 1
        sheet.write(y, x, 'Inv Amount' + '\n' + 'Before Rebate', title4)
        x += 1
        sheet.write(y, x, 'Outstanding', title4)
        x += 1
        sheet.write(y, x, 'Payment Terms', title4)
        x += 1
        sheet.write(y, x, 'Expiry' + '\n' + 'Date', title4)
        x += 1

        x = 0
        y = 4

        invoice_sorted = sorted(
          obj.invoice_ids, 
          key=lambda inv: (inv.partner_id.name or '', inv.invoice_date or date.min)
          )
        for inv in invoice_sorted:
          numbering += 1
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
          if get_rebate_account and inv.is_rebate and inv.rebate_amount > 0:
            invlines = inv.invoice_line_ids.filtered(lambda x: x.account_id.id != get_rebate_account)
            for line in invlines:
              amount_before_rebate += line.price_total
          else:
            amount_before_rebate = inv.amount_total_signed

          if is_due == True:
            #Invoice date
            sheet.write(y, x, invoice_date, content_red)
            x += 1
            
            #Customer Name
            sheet.write(y, x, inv.partner_id.name or '', content_red)
            x += 1

            #Invoice No
            sheet.write(y, x, inv.name or '', content_red)
            x += 1

            #Jobsite Address
            sheet.write(y, x, inv.jobsite_address or '', content_red)
            x += 1

            #Invoice Amount
            sheet.write(y, x, inv.amount_total_signed or '0', content3_red)
            x += 1

            #Amount before rebate
            sheet.write(y, x, amount_before_rebate, content3_red)
            x += 1

            #Outstanding
            sheet.write(y, x, inv.amount_residual_signed or '0', content3_red)
            x += 1

            #Payment Terms
            sheet.write(y, x, inv.invoice_payment_term_id.name or '', content_red)
            x += 1

            #Expiry date
            sheet.write(y, x, expiry_days, content_red)
            x += 1
          else:
            #Invoice date
            sheet.write(y, x, invoice_date, content1)
            x += 1
            
            #Customer Name
            sheet.write(y, x, inv.partner_id.name or '', content1)
            x += 1

            #Invoice No
            sheet.write(y, x, inv.name or '', content1)
            x += 1

            #Jobsite Address
            sheet.write(y, x, inv.jobsite_address or '', content1)
            x += 1

            #Invoice Amount
            sheet.write(y, x, inv.amount_total_signed or '0', content3)
            x += 1

            #Amount before rebate
            sheet.write(y, x, amount_before_rebate, content3)
            x += 1

            #Outstanding
            sheet.write(y, x, inv.amount_residual_signed or '0', content3)
            x += 1

            #Payment Terms
            sheet.write(y, x, inv.invoice_payment_term_id.name or '', content1)
            x += 1

            #Expiry date
            sheet.write(y, x, expiry_days, content1)
            x += 1

          x = 0
          y += 1



          